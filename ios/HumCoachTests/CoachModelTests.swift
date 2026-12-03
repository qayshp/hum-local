import Foundation
import XCTest
@testable import HumCoach

final class CoachModelTests: XCTestCase {
    private let running = Data([0x21, 1, 1])
    private let paused = Data([0x21, 1, 0])
    private let ended = Data([0x21, 0, 0])

    @MainActor
    func testCompletedBrushingsPersistSeparatelyForSameNameBrushes() async throws {
        let directory = try testDirectory()
        defer { try? FileManager.default.removeItem(at: directory) }
        let destination = directory.appending(path: "brushings.json")
        let first = DiscoveredBrush(id: UUID(), name: "Hum", rssi: -53)
        let second = DiscoveredBrush(id: UUID(), name: "Hum", rssi: -68)
        var monotonic: TimeInterval = 10
        let start = Date(timeIntervalSince1970: 100)
        let model = CoachModel(historyURL: destination, clock: { monotonic }, wallTime: { start })
        model.receive(running, from: first)
        monotonic = 28
        model.receive(paused, from: first)
        monotonic = 38
        model.receive(running, from: first)
        monotonic = 65
        model.receive(ended, from: first)
        model.receive(ended, from: first)
        monotonic = 70
        model.receive(running, from: second)
        monotonic = 90
        model.receive(ended, from: second)

        let reopened = CoachModel(historyURL: destination)
        XCTAssertEqual(reopened.history.map(\.brushID), [second.id, first.id])
        XCTAssertEqual(reopened.history.map(\.motorSeconds), [20, 45])
        XCTAssertEqual(reopened.history.map(\.observedStart), [start, start])
        XCTAssertNil(reopened.historyError)
    }

    @MainActor
    func testDemoPausesAndFinishesWithoutHistory() async throws {
        let directory = try testDirectory()
        defer { try? FileManager.default.removeItem(at: directory) }
        let destination = directory.appending(path: "brushings.json")
        var monotonic: TimeInterval = 100
        let model = CoachModel(historyURL: destination, clock: { monotonic })
        model.startDemo()
        monotonic = 105.25
        model.tick()
        XCTAssertEqual(model.timer.phase, .paused)
        XCTAssertEqual(model.timer.elapsed, 40)
        monotonic = 106
        model.tick()
        XCTAssertEqual(model.timer.elapsed, 40)
        monotonic = 117
        model.tick()
        XCTAssertEqual(model.timer.phase, .ended)
        XCTAssertEqual(model.timer.elapsed, 120)
        XCTAssertTrue(model.timer.reachedGoal)
        XCTAssertFalse(model.isDemoRunning)
        XCTAssertTrue(model.history.isEmpty)
        XCTAssertFalse(FileManager.default.fileExists(atPath: destination.path))
    }

    @MainActor
    func testObservedDisconnectDoesNotCreateACompletedBrushing() async throws {
        let directory = try testDirectory()
        defer { try? FileManager.default.removeItem(at: directory) }
        let destination = directory.appending(path: "brushings.json")
        let brush = DiscoveredBrush(id: UUID(), name: "Hum", rssi: -53)
        var monotonic: TimeInterval = 10
        let model = CoachModel(historyURL: destination, clock: { monotonic })
        model.receive(running, from: brush)
        monotonic = 20
        model.disconnect()
        monotonic = 28
        model.receive(ended, from: brush)
        XCTAssertEqual(model.timer.phase, .interrupted)
        XCTAssertEqual(model.timer.elapsed, 10)
        XCTAssertTrue(model.history.isEmpty)
        XCTAssertFalse(FileManager.default.fileExists(atPath: destination.path))
    }

    @MainActor
    func testUnreadableHistoryStaysAvailableForRecovery() async throws {
        let directory = try testDirectory()
        defer { try? FileManager.default.removeItem(at: directory) }
        let destination = directory.appending(path: "brushings.json")
        let original = Data("old unreadable data".utf8)
        try original.write(to: destination)
        let brush = DiscoveredBrush(id: UUID(), name: "Hum", rssi: -53)
        var monotonic: TimeInterval = 10
        let model = CoachModel(historyURL: destination, clock: { monotonic })
        model.receive(running, from: brush)
        monotonic = 30
        model.receive(ended, from: brush)
        XCTAssertEqual(model.history.first?.motorSeconds, 20)
        XCTAssertNotNil(model.historyError)
        XCTAssertEqual(try Data(contentsOf: destination), original)
    }

    private func testDirectory() throws -> URL {
        let directory = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: false)
        return directory
    }
}
