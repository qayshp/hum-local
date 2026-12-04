import Foundation

enum GuidedSurfaceFeedback: Equatable {
    case collecting, uncertain, estimated(String)
}

struct GuidedSurfaceEstimateTrial {
    private var window: SurfaceEstimateWindow
    private var motorActive = false
    private var prompt: String?
    private var lastPacketMS: Int?
    private(set) var feedback = GuidedSurfaceFeedback.collecting

    init(model: SurfaceEstimateModel, accelerometerScale: Double, gyroscopeScale: Double) {
        window = SurfaceEstimateWindow(model: model, accelerometerScale: accelerometerScale,
                                       gyroscopeScale: gyroscopeScale)
    }

    mutating func updateMotor(active: Bool) {
        guard motorActive != active else { return }
        motorActive = active
        resetWindow()
    }

    mutating func advance(to elapsedMS: Int, prompt: String?) {
        if prompt != self.prompt || lastPacketMS.map({ elapsedMS - $0 > 250 }) == true {
            resetWindow()
        }
        self.prompt = prompt
    }

    @discardableResult
    mutating func feed(_ packet: Data, at elapsedMS: Int, prompt: String?) -> SurfaceEstimate? {
        advance(to: elapsedMS, prompt: prompt)
        guard motorActive, let prompt else { return nil }
        lastPacketMS = elapsedMS
        switch window.feed(packet, at: elapsedMS, prompt: prompt) {
        case .result(let result):
            feedback = result.zone.map(GuidedSurfaceFeedback.estimated) ?? .uncertain
            return result
        case .reset:
            feedback = .collecting
        case nil:
            break
        }
        return nil
    }

    mutating func resetWindow() {
        window.reset()
        lastPacketMS = nil
        feedback = .collecting
    }
}

struct SurfaceModelStore: Sendable {
    let directory: URL

    func load(for brush: UUID) throws -> SurfaceEstimateModel? {
        do {
            return try SurfaceEstimateModel.decode(read(url(for: brush)))
        } catch let error as CocoaError where error.code == .fileReadNoSuchFile || error.code == .fileNoSuchFile {
            return nil
        }
    }

    func importModel(from source: URL, for brush: UUID) throws -> SurfaceEstimateModel {
        let hasAccess = source.startAccessingSecurityScopedResource()
        defer { if hasAccess { source.stopAccessingSecurityScopedResource() } }
        let data = try read(source)
        let model = try SurfaceEstimateModel.decode(data)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        try data.write(to: url(for: brush), options: .atomic)
        return model
    }

    private func url(for brush: UUID) -> URL {
        directory.appending(path: brush.uuidString.lowercased() + ".json")
    }

    private func read(_ source: URL) throws -> Data {
        let values = try source.resourceValues(forKeys: [.isRegularFileKey, .fileSizeKey])
        guard values.isRegularFile == true, (values.fileSize ?? 0) <= SurfaceEstimateModel.maximumBytes else {
            throw ModelFileError()
        }
        let file = try FileHandle(forReadingFrom: source)
        defer { try? file.close() }
        var data = Data()
        while let chunk = try file.read(upToCount: 1024 * 1024), !chunk.isEmpty {
            guard chunk.count <= SurfaceEstimateModel.maximumBytes - data.count else { throw ModelFileError() }
            data.append(chunk)
        }
        return data
    }

    private struct ModelFileError: LocalizedError {
        let errorDescription: String? = "Choose a Hum Coach surface model file of 8 MiB or less."
    }
}
