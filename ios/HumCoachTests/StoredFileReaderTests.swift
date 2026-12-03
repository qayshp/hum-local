import Foundation
import XCTest
@testable import HumCoach

// Synthetic file trailers were calculated separately with Python's zlib.crc32.
private func hex(_ value: String) -> Data {
    var result = Data()
    var index = value.startIndex
    while index < value.endIndex {
        let next = value.index(index, offsetBy: 2)
        result.append(UInt8(value[index..<next], radix: 16)!)
        index = next
    }
    return result
}

private let classic = hex("01021a00000000f15365000200f40181a65a0000000000000000000000000000f5e196cf")
private let unfamiliar = hex("0803070000006578616d706c657d1652f8")
private let emptyClassic = hex("01020900000000f15365000000f401727bc176")
private enum FixtureError: Error { case wire, storage }

@MainActor
private final class TestFileTransport: StoredFileTransport {
    var fileLinkAvailable = true
    var countReply = hex("ff000200")
    var countReplies = [Data]()
    var requestFailure: StoredFileRequest?
    var chunks = [Data]()
    var downloads = [[Data]]()
    var afterDownload: (() -> Void)?
    var commands = [StoredFileRequest]()
    var events = [String]()
    private var receiver: AsyncThrowingStream<Data, Error>.Continuation?

    func prepareFileTransfer() async throws { events.append("prepare") }

    func command(_ request: StoredFileRequest) async throws -> Data {
        commands.append(request)
        events.append(String(describing: request))
        if request == requestFailure {
            fileLinkAvailable = false
            throw FixtureError.wire
        }
        switch request {
        case .count: return countReplies.isEmpty ? countReply : countReplies.removeFirst()
        case .download:
            XCTAssertNotNil(receiver)
            let next = downloads.isEmpty ? chunks : downloads.removeFirst()
            for chunk in next { receiver?.yield(chunk) }
            receiver?.finish()
            afterDownload?()
            return hex("ff00")
        case .close: return Data()
        case .open, .select: return hex("ff00")
        }
    }

    func subscribeFileData() async throws -> AsyncThrowingStream<Data, Error> {
        XCTAssertNil(receiver, "Finish the preceding file before subscribing again")
        events.append("subscribe")
        return AsyncThrowingStream { receiver = $0 }
    }

    func finishFileData() {
        events.append("finish-data")
        receiver?.finish()
        receiver = nil
    }

    func finishFileTransfer() {
        events.append("finish")
        receiver?.finish()
        fileLinkAvailable = false
    }
}

final class StoredFileReaderTests: XCTestCase {
    @MainActor
    func testReadsFirstOnlyAndPreservesFileBeforeCloseForNewAndDuplicateReceipts() async throws {
        for isNew in [true, false] {
            let transport = TestFileTransport()
            transport.chunks = [classic.prefix(2), classic[2..<5], classic[5..<20], classic.suffix(from: 20)]
            let result = try await readFirstStoredBrushing(from: transport) { data, count in
                transport.events.append("save")
                XCTAssertEqual(data, classic)
                XCTAssertEqual(count, 2)
                return isNew
            }
            XCTAssertEqual(result.savedNew, isNew)
            XCTAssertEqual(result.pendingCount, 2)
            XCTAssertNil(result.cleanupWarning)
            XCTAssertEqual(transport.events, ["prepare", "open", "count", "select", "subscribe",
                                              "download", "finish-data", "save", "close", "finish"])
            XCTAssertEqual(transport.commands.map(\.bytes), ["0000", "0101", "0201", "03", "0001"].map(hex))
        }
    }

    @MainActor
    func testQueuePersistsThreeDistinctFilesAndRechecksCountAfterEach() async throws {
        let transport = TestFileTransport()
        transport.countReply = hex("ff000300")
        transport.downloads = [[classic.prefix(5), classic.dropFirst(5)], [unfamiliar], [emptyClassic]]
        var saved = [Data]()
        let result = try await readStoredBrushingQueue(from: transport, shouldStop: { false }) { data, pending in
            transport.events.append("save")
            XCTAssertEqual(pending, 3)
            saved.append(data)
            return data != classic
        }
        XCTAssertEqual(saved, [classic, unfamiliar, emptyClassic])
        XCTAssertEqual(result.pendingBefore, 3)
        XCTAssertEqual(result.pendingAfter, 3)
        XCTAssertEqual(result.distinctFiles, 3)
        XCTAssertEqual(result.savedNew, 2)
        XCTAssertEqual(result.stopReason, .complete)
        XCTAssertNil(result.warning)
        let oneFile = ["select", "subscribe", "download", "finish-data", "save", "count"]
        XCTAssertEqual(transport.events, ["prepare", "open", "count"] + oneFile + oneFile + oneFile
                       + ["close", "finish"])
        XCTAssertEqual(transport.commands.map(\.bytes), ["0000", "0101", "0201", "03", "0101", "0201", "03",
                                                         "0101", "0201", "03", "0101", "0001"].map(hex))
    }

    @MainActor
    func testQueueStopsAtRepeatAndStillRechecksTheCount() async throws {
        let transport = TestFileTransport()
        transport.countReply = hex("ff000300")
        transport.downloads = [[classic], [classic], [unfamiliar]]
        var saved = [Data]()
        let result = try await readStoredBrushingQueue(from: transport, shouldStop: { false }) { data, _ in
            saved.append(data)
            return true
        }
        XCTAssertEqual(saved, [classic])
        XCTAssertEqual(result.pendingBefore, 3)
        XCTAssertEqual(result.pendingAfter, 3)
        XCTAssertEqual(result.distinctFiles, 1)
        XCTAssertEqual(result.savedNew, 1)
        XCTAssertEqual(result.stopReason, .repeatedFile)
        XCTAssertNil(result.warning)
        XCTAssertEqual(transport.commands, [.open, .count, .select, .download, .count, .select, .download, .count, .close])
    }

    @MainActor
    func testQueueStopsAfterCountChangesEvenIfThereIsAnotherFile() async throws {
        let transport = TestFileTransport()
        transport.countReplies = [hex("ff000300"), hex("ff000200")]
        transport.downloads = [[classic], [unfamiliar]]
        let result = try await readStoredBrushingQueue(from: transport, shouldStop: { false }) { data, _ in
            XCTAssertEqual(data, classic)
            return true
        }
        XCTAssertEqual(result.pendingBefore, 3)
        XCTAssertEqual(result.pendingAfter, 2)
        XCTAssertEqual(result.distinctFiles, 1)
        XCTAssertEqual(result.stopReason, .countChanged)
        XCTAssertNil(result.warning)
        XCTAssertEqual(transport.commands, [.open, .count, .select, .download, .count, .close])
    }

    @MainActor
    func testQueueStopDuringFirstDownloadFinishesThatFileAndItsCountCheck() async throws {
        let transport = TestFileTransport()
        transport.downloads = [[classic], [unfamiliar]]
        var stopping = false
        transport.afterDownload = { stopping = true }
        let result = try await readStoredBrushingQueue(from: transport, shouldStop: { stopping }) { data, _ in
            XCTAssertEqual(data, classic)
            return true
        }
        XCTAssertEqual(result.pendingBefore, 2)
        XCTAssertEqual(result.pendingAfter, 2)
        XCTAssertEqual(result.distinctFiles, 1)
        XCTAssertEqual(result.stopReason, .stopped)
        XCTAssertNil(result.warning)
        XCTAssertEqual(transport.commands, [.open, .count, .select, .download, .count, .close])
    }

    @MainActor
    func testQueueEmptyAndAlreadyStoppedNeverAskForAFile() async throws {
        let stoppedTransport = TestFileTransport()
        let stopped = try await readStoredBrushingQueue(from: stoppedTransport, shouldStop: { true }) { _, _ in
            XCTFail("Stopping before the operation must skip every request")
            return true
        }
        XCTAssertNil(stopped.pendingBefore)
        XCTAssertNil(stopped.pendingAfter)
        XCTAssertEqual(stopped.distinctFiles, 0)
        XCTAssertEqual(stopped.stopReason, .stopped)
        XCTAssertTrue(stoppedTransport.events.isEmpty)

        let emptyTransport = TestFileTransport()
        emptyTransport.countReply = hex("ff000000")
        let empty = try await readStoredBrushingQueue(from: emptyTransport, shouldStop: { false }) { _, _ in
            XCTFail("The empty queue has no files")
            return true
        }
        XCTAssertEqual(empty.pendingBefore, 0)
        XCTAssertNil(empty.pendingAfter)
        XCTAssertEqual(empty.distinctFiles, 0)
        XCTAssertEqual(empty.stopReason, .empty)
        XCTAssertEqual(emptyTransport.commands, [.open, .count, .close])
    }

    @MainActor
    func testQueueKeepsFirstFileWhenSecondFrameOrCountIsInvalid() async throws {
        var corrupt = unfamiliar
        corrupt[corrupt.startIndex] ^= 1
        for badCount in [false, true] {
            let transport = TestFileTransport()
            transport.downloads = [[classic], [badCount ? unfamiliar : corrupt]]
            if badCount { transport.countReplies = [hex("ff000200"), hex("ff00")] }
            var saved = [Data]()
            let result = try await readStoredBrushingQueue(from: transport, shouldStop: { false }) { data, _ in
                saved.append(data)
                return true
            }
            XCTAssertEqual(saved, [classic])
            XCTAssertEqual(result.pendingBefore, 2)
            XCTAssertNil(result.pendingAfter)
            XCTAssertEqual(result.distinctFiles, 1)
            XCTAssertEqual(result.savedNew, 1)
            XCTAssertEqual(result.stopReason, .interrupted)
            XCTAssertNotNil(result.warning)
            XCTAssertEqual(transport.commands.filter { $0 == .select }.count, badCount ? 1 : 2)
            XCTAssertEqual(transport.commands.last, .close)
            XCTAssertEqual(transport.events.last, "finish")
        }
    }

    @MainActor
    func testQueueKeepsFirstFileWhenSecondSaveOrFinalCloseFails() async throws {
        for storageFailure in [true, false] {
            let transport = TestFileTransport()
            transport.downloads = [[classic], [unfamiliar]]
            if !storageFailure { transport.requestFailure = .close }
            var saved = [Data]()
            let result = try await readStoredBrushingQueue(from: transport, shouldStop: { false }) { data, _ in
                if storageFailure && data != classic { throw FixtureError.storage }
                saved.append(data)
                return true
            }
            XCTAssertEqual(saved, storageFailure ? [classic] : [classic, unfamiliar])
            XCTAssertEqual(result.pendingBefore, 2)
            XCTAssertEqual(result.pendingAfter, storageFailure ? nil : 2)
            XCTAssertEqual(result.distinctFiles, storageFailure ? 1 : 2)
            XCTAssertEqual(result.stopReason, storageFailure ? .interrupted : .complete)
            XCTAssertNotNil(result.warning)
            XCTAssertEqual(transport.commands.last, .close)
            XCTAssertEqual(transport.events.last, "finish")
        }
    }

    @MainActor
    func testQueueTaskCancellationKeepsFirstFileAndDoesNotReuseTheLink() async throws {
        let transport = TestFileTransport()
        transport.downloads = [[classic], [unfamiliar]]
        let task = Task { @MainActor in
            try await readStoredBrushingQueue(from: transport, shouldStop: { false }) { data, _ in
                XCTAssertEqual(data, classic)
                withUnsafeCurrentTask { $0?.cancel() }
                return true
            }
        }
        let result = try await task.value
        XCTAssertEqual(result.pendingBefore, 2)
        XCTAssertNil(result.pendingAfter)
        XCTAssertEqual(result.distinctFiles, 1)
        XCTAssertEqual(result.stopReason, .interrupted)
        XCTAssertNotNil(result.warning)
        XCTAssertEqual(transport.commands, [.open, .count, .select, .download])
        XCTAssertEqual(transport.events.last, "finish")
    }

    @MainActor
    func testEmptyQueueSkipsSelectionAndDataSubscription() async throws {
        let transport = TestFileTransport()
        transport.countReply = hex("ff000000")
        let result = try await readFirstStoredBrushing(from: transport) { _, _ in XCTFail("Nothing to save"); return false }
        XCTAssertEqual(result.pendingCount, 0)
        XCTAssertNil(result.savedNew)
        XCTAssertNil(result.cleanupWarning)
        XCTAssertEqual(transport.events, ["prepare", "open", "count", "close", "finish"])
    }

    @MainActor
    func testSavesUnfamiliarCRCVerifiedBytesAndReportsCleanupFailures() async throws {
        for disconnectBeforeClose in [true, false] {
            let transport = TestFileTransport()
            transport.chunks = [unfamiliar]
            transport.requestFailure = .close
            let result = try await readFirstStoredBrushing(from: transport) { data, _ in
                XCTAssertEqual(data, unfamiliar)
                if disconnectBeforeClose { transport.fileLinkAvailable = false }
                return true
            }
            XCTAssertEqual(result.savedNew, true)
            XCTAssertNotNil(result.cleanupWarning)
            XCTAssertEqual(transport.commands.contains(.close), !disconnectBeforeClose)
            XCTAssertEqual(transport.events.last, "finish")
        }
    }

    @MainActor
    func testMalformedCRCTruncationAndLengthLimitsNeverSave() async {
        var badCRC = classic
        badCRC[0] ^= 1
        for chunks in [[badCRC], [classic.prefix(7)], [hex("010201280000")], [classic + Data([0xff])],
                       [Data(repeating: 0, count: 10251)], [classic.prefix(6), Data(repeating: 0, count: 300)]] {
            let transport = TestFileTransport()
            transport.chunks = chunks
            do {
                _ = try await readFirstStoredBrushing(from: transport) { _, _ in XCTFail("Invalid file saved"); return true }
                XCTFail("An invalid file should fail")
            } catch {
                XCTAssertEqual(transport.commands.last, .close)
                XCTAssertEqual(transport.events.last, "finish")
            }
        }
    }

    @MainActor
    func testReplyFailuresDoNotSelectOrReuseAnUncertainLink() async {
        for reply in [hex("ff"), hex("ff00"), hex("ff00ffff"), hex("ff010000")] {
            let transport = TestFileTransport()
            transport.countReply = reply
            do {
                _ = try await readFirstStoredBrushing(from: transport) { _, _ in XCTFail(); return false }
                XCTFail("Invalid count")
            } catch {
                XCTAssertFalse(transport.commands.contains(.select))
                XCTAssertEqual(transport.commands.contains(.close), reply.count >= 2)
                XCTAssertEqual(transport.events.last, "finish")
            }
        }
        let transport = TestFileTransport()
        transport.requestFailure = .download
        do {
            _ = try await readFirstStoredBrushing(from: transport) { _, _ in XCTFail(); return false }
            XCTFail("Download failed")
        } catch {
            XCTAssertEqual(transport.commands.last, .download)
            XCTAssertEqual(transport.events.last, "finish")
        }
    }

    @MainActor
    func testStorageFailureClosesAndRemainsAnError() async {
        let transport = TestFileTransport()
        transport.chunks = [classic]
        do {
            _ = try await readFirstStoredBrushing(from: transport) { _, _ in throw FixtureError.storage }
            XCTFail("Saving should fail")
        } catch FixtureError.storage {
            XCTAssertEqual(transport.commands.last, .close)
            XCTAssertEqual(transport.events.last, "finish")
        } catch {
            XCTFail("Expected the storage error")
        }
    }

    func testOnlyValidClassicV2FramesHaveTimingIncludingNonzeroStatusAndPartialMask() throws {
        let nonzeroStart = (Data([0xaa]) + classic).dropFirst()
        let timing = try XCTUnwrap(ClassicFileTiming.decode(nonzeroStart))
        XCTAssertEqual(timing.timestamp.timeIntervalSince1970, 1_700_000_000)
        XCTAssertEqual(timing.motorSeconds, 0.5)
        let masks = hex("01025300000000f15365000900f40105") + Data(repeating: 0, count: 64)
            + hex("ff0000000000000000daa2d887")
        XCTAssertEqual(ClassicFileTiming.decode(masks)?.motorSeconds, 1.5)
        let empty = hex("01020900000000f15365000000f401727bc176")
        XCTAssertEqual(ClassicFileTiming.decode(empty)?.motorSeconds, 0)
        let failed = try XCTUnwrap(ClassicFileTiming.decode(hex("01020900000000f15365010000f401c252a14b")))
        XCTAssertNil(failed.motorSeconds)
        for invalidTiming in [unfamiliar, hex("01021200000000f15365000100f401018000000000000000c5816dce"),
                              hex("01020a00000000f15365000100f401008d327e2d"),
                              hex("01020900000000f15365000000fa006a66459f")] {
            XCTAssertTrue(isVerifiedStoredFrame(invalidTiming))
            XCTAssertNil(ClassicFileTiming.decode(invalidTiming))
        }
        XCTAssertFalse(isVerifiedStoredFrame(classic + Data([0])))
        XCTAssertFalse(isVerifiedStoredFrame(classic.dropLast()))
        XCTAssertFalse(isVerifiedStoredFrame(Data()))
        let maximum = hex("080300280000") + Data(repeating: 0, count: 10_240) + hex("c8ca1225")
        XCTAssertTrue(isVerifiedStoredFrame(maximum))
    }
}
