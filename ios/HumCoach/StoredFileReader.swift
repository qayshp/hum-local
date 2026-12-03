import Foundation

enum StoredFileRequest: Equatable {
    case open, count, select, download, close

    var bytes: Data {
        switch self {
        case .open: return Data([0x00, 0x00])
        case .count: return Data([0x01, 0x01])
        case .select: return Data([0x02, 0x01])
        case .download: return Data([0x03])
        case .close: return Data([0x00, 0x01])
        }
    }
}

@MainActor
protocol StoredFileTransport: AnyObject {
    var fileLinkAvailable: Bool { get }
    func prepareFileTransfer() async throws
    func command(_ request: StoredFileRequest) async throws -> Data
    func subscribeFileData() async throws -> AsyncThrowingStream<Data, Error>
    func finishFileTransfer()
}

struct StoredFileRead {
    let pendingCount: Int
    let savedNew: Bool?
    let cleanupWarning: String?
}

private struct FileReadError: LocalizedError {
    let errorDescription: String?
    init(_ message: String) { errorDescription = message }
}

private extension Data {
    func fileUInt16(at offset: Int) -> UInt16 {
        let i = startIndex + offset
        return UInt16(self[i]) | UInt16(self[i + 1]) << 8
    }

    func fileUInt32(at offset: Int) -> UInt32 {
        UInt32(fileUInt16(at: offset)) | UInt32(fileUInt16(at: offset + 2)) << 16
    }
}

private let maxPayload = 10_240

private func frameLength(_ data: Data) throws -> Int {
    guard data.count >= 6 else { throw FileReadError("The file header is incomplete.") }
    let payload = data.fileUInt32(at: 2)
    guard payload <= maxPayload else { throw FileReadError("The file exceeds the 10240-byte payload limit.") }
    return 6 + Int(payload) + 4
}

private func verifyFrame(_ data: Data) throws {
    guard try frameLength(data) == data.count else { throw FileReadError("The file length differs from its header.") }
    var crc = UInt32.max
    for byte in data.dropLast(4) {
        crc ^= UInt32(byte)
        for _ in 0..<8 {
            crc = (crc & 1 == 0) ? (crc >> 1) : ((crc >> 1) ^ 0xedb88320)
        }
    }
    guard ~crc == data.fileUInt32(at: data.count - 4) else { throw FileReadError("The file failed its CRC32 check.") }
}

func isVerifiedStoredFrame(_ data: Data) -> Bool {
    (try? verifyFrame(data)) != nil
}

@MainActor
private func readFrame(_ stream: AsyncThrowingStream<Data, Error>) async throws -> Data {
    var frame = Data()
    var expected: Int?
    for try await chunk in stream {
        try Task.checkCancellation()
        guard chunk.count <= (expected ?? (maxPayload + 10)) - frame.count else {
            throw FileReadError("Received more data than the file permits.")
        }
        frame.append(chunk)
        if expected == nil, frame.count >= 6 {
            expected = try frameLength(frame)
        }
        if let expected, frame.count >= expected {
            try verifyFrame(frame)
            return frame
        }
    }
    try Task.checkCancellation()
    throw FileReadError("The file stream ended before the complete record arrived.")
}

@MainActor
func readFirstStoredBrushing(
    from transport: any StoredFileTransport, save: (Data, Int) throws -> Bool
) async throws -> StoredFileRead {
    defer { transport.finishFileTransfer() }
    var reliableReply = true

    func checkedCommand(_ request: StoredFileRequest) async throws -> Data {
        try Task.checkCancellation()
        let reply = try await transport.command(request)
        guard reply.count >= 2 else {
            reliableReply = false
            throw FileReadError("The brush sent an incomplete file-command acknowledgment.")
        }
        let status = reply[reply.startIndex + 1]
        guard status == 0 else { throw FileReadError("The brush returned file-command status \(status).") }
        return reply
    }

    try Task.checkCancellation()
    try await transport.prepareFileTransfer()
    _ = try await checkedCommand(.open)
    let count: Int
    let saved: Bool?
    do {
        let reply = try await checkedCommand(.count)
        guard reply.count >= 4 else { throw FileReadError("The pending file count is incomplete.") }
        count = Int(Int16(bitPattern: reply.fileUInt16(at: 2)))
        guard count >= 0 else { throw FileReadError("The brush reported a negative pending file count.") }
        if count == 0 {
            saved = nil
        } else {
            _ = try await checkedCommand(.select)
            let stream = try await transport.subscribeFileData()
            // The data characteristic can deliver the entire file before the command acknowledgment.
            _ = try await checkedCommand(.download)
            let frame = try await readFrame(stream)
            saved = try save(frame, count)
        }
    } catch {
        if transport.fileLinkAvailable && reliableReply && !Task.isCancelled {
            _ = try? await transport.command(.close)
        }
        throw error
    }

    var warning: String?
    if !transport.fileLinkAvailable {
        warning = "The connection ended before the file session could be closed."
    } else if Task.isCancelled {
        warning = "The read was cancelled before the file session could be closed."
    } else {
        do {
            // An acknowledgment can be empty for close.
            _ = try await transport.command(.close)
        } catch {
            warning = "Could not confirm the file session closed. \(error.localizedDescription)"
        }
    }
    return StoredFileRead(pendingCount: count, savedNew: saved, cleanupWarning: warning)
}

struct ClassicFileTiming {
    let timestamp: Date
    let motorSeconds: Double?

    static func decode(_ data: Data) -> Self? {
        guard isVerifiedStoredFrame(data), data.count >= 19 else { return nil }
        let start = data.startIndex
        guard data[start] == 1, data[start + 1] == 2, data.fileUInt16(at: 13) == 500 else { return nil }
        let timestamp = Date(timeIntervalSince1970: Double(data.fileUInt32(at: 6)))
        guard data[start + 10] == 0 else { return Self(timestamp: timestamp, motorSeconds: nil) }
        let count = Int(data.fileUInt16(at: 11))
        guard data.count == 19 + count * 8 + (count + 7) / 8 else { return nil }
        var cursor = start + 15
        var active = 0
        for first in stride(from: 0, to: count, by: 8) {
            let mask = data[cursor]
            cursor += 1
            for bit in 0..<min(8, count - first) {
                for index in cursor..<(cursor + 3) {
                    guard (-90...90).contains(Int8(bitPattern: data[index])) else { return nil }
                }
                if mask & (1 << bit) != 0 { active += 1 }
                cursor += 8
            }
        }
        return Self(timestamp: timestamp, motorSeconds: Double(active) * 0.5)
    }
}
