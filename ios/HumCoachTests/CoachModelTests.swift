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

    @MainActor
    func testBrushHandoffKeepsThePersonRecordedAtTheStart() async throws {
        let directory = try testDirectory()
        defer { try? FileManager.default.removeItem(at: directory) }
        let destination = directory.appending(path: "brushings.json")
        let original = DiscoveredBrush(id: UUID(), name: "Hum", rssi: -40)
        let replacement = DiscoveredBrush(id: UUID(), name: "Hum", rssi: -48)
        var monotonic: TimeInterval = 10
        let model = CoachModel(historyURL: destination, clock: { monotonic })
        XCTAssertTrue(model.addFamilyPerson("Alex"))
        let alex = try XCTUnwrap(model.family.people.last?.id)
        XCTAssertTrue(model.addFamilyPerson("Morgan"))
        let morgan = try XCTUnwrap(model.family.people.last?.id)
        model.assignBrush(original.id, to: alex)
        model.assignBrush(replacement.id, to: alex)

        model.receive(running, from: original)
        model.assignBrush(original.id, to: morgan)
        monotonic = 45
        model.receive(ended, from: original)
        monotonic = 50
        model.receive(running, from: original)
        monotonic = 75
        model.receive(ended, from: original)
        monotonic = 80
        model.receive(running, from: replacement)
        monotonic = 110
        model.receive(ended, from: replacement)
        XCTAssertTrue(model.renameFamilyPerson(alex, to: "A"))

        let reopened = CoachModel(historyURL: destination)
        XCTAssertEqual(reopened.family.brushAssignments, [original.id: morgan, replacement.id: alex])
        XCTAssertEqual(reopened.family.displayName(for: alex), "A")
        XCTAssertEqual(reopened.history.map(\.personID), [alex, morgan, alex])
        XCTAssertEqual(reopened.history.map(\.motorSeconds), [30, 25, 35])
    }

    @MainActor
    func testExistingObservationCanBeAssignedAndUnassigned() async throws {
        let directory = try testDirectory()
        defer { try? FileManager.default.removeItem(at: directory) }
        let destination = directory.appending(path: "brushings.json")
        let id = UUID()
        let brushID = UUID()
        let json = """
            [{"id":"\(id)","brushID":"\(brushID)","brushName":"Hum","observedStart":100,"motorSeconds":35}]
            """
        try Data(json.utf8).write(to: destination)
        let model = CoachModel(historyURL: destination)
        XCTAssertNil(try XCTUnwrap(model.history.first).personID)
        XCTAssertTrue(model.addFamilyPerson("Alex"))
        let alex = try XCTUnwrap(model.family.people.last?.id)
        model.assignObserved(id, to: alex)

        let reopened = CoachModel(historyURL: destination)
        let entry = try XCTUnwrap(reopened.history.first)
        XCTAssertEqual(entry.personID, alex)
        XCTAssertEqual(entry.brushID, brushID)
        XCTAssertEqual(entry.motorSeconds, 35)
        XCTAssertEqual(entry.observedStart, Date(timeIntervalSinceReferenceDate: 100))
        reopened.assignObserved(id, to: nil)
        let unassigned = CoachModel(historyURL: destination)
        XCTAssertNil(try XCTUnwrap(unassigned.history.first).personID)
    }

    @MainActor
    func testSavedRecordingRequiresItsOwnAssignment() async throws {
        let directory = try testDirectory()
        defer { try? FileManager.default.removeItem(at: directory) }
        let destination = directory.appending(path: "brushings.json")
        let archive = StoredBrushingArchive(directory: directory.appending(path: "stored-brushings"))
        let brush = DiscoveredBrush(id: UUID(), name: "Hum", rssi: -40)
        let frame = Data([0xfe, 0x01, 0, 0, 0, 0, 0x7a, 0xf0, 0x3a, 0xa3])
        let saved = try archive.save(frame, brush: brush, pendingCount: 1, at: Date())
        let model = CoachModel(historyURL: destination)
        XCTAssertTrue(model.addFamilyPerson("Alex"))
        let alex = try XCTUnwrap(model.family.people.last?.id)
        XCTAssertTrue(model.addFamilyPerson("Morgan"))
        let morgan = try XCTUnwrap(model.family.people.last?.id)
        model.assignBrush(brush.id, to: alex)
        XCTAssertNil(model.family.storedAssignments[saved.record.id])

        model.assignStored(saved.record.id, to: alex)
        model.assignBrush(brush.id, to: morgan)

        let reopened = CoachModel(historyURL: destination)
        XCTAssertEqual(reopened.family.storedAssignments[saved.record.id], alex)
        XCTAssertEqual(reopened.family.brushAssignments[brush.id], morgan)
        XCTAssertEqual(reopened.storedHistory.first?.frame, frame)
    }

    @MainActor
    func testDamagedFamilySettingsArePreservedWhileObservationsContinue() async throws {
        let directory = try testDirectory()
        defer { try? FileManager.default.removeItem(at: directory) }
        let familyFile = directory.appending(path: "family.json")
        let existing = Data("old unreadable family data".utf8)
        try existing.write(to: familyFile)
        let destination = directory.appending(path: "brushings.json")
        let brush = DiscoveredBrush(id: UUID(), name: "Hum", rssi: -40)
        var monotonic: TimeInterval = 10
        let model = CoachModel(historyURL: destination, clock: { monotonic })
        XCTAssertFalse(model.addFamilyPerson("Alex"))
        XCTAssertNotNil(model.familyError)
        model.receive(running, from: brush)
        monotonic = 40
        model.receive(ended, from: brush)

        let reopened = CoachModel(historyURL: destination)
        let entry = try XCTUnwrap(reopened.history.first)
        XCTAssertNil(entry.personID)
        XCTAssertEqual(entry.motorSeconds, 30)
        XCTAssertEqual(try Data(contentsOf: familyFile), existing)
    }

    private func testDirectory() throws -> URL {
        let directory = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: false)
        return directory
    }
}
