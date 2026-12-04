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
    func testImportStoredCheckupFromSelectedFileMatchesTheOriginalAndPersists() async throws {
        let directory = try testDirectory()
        defer { try? FileManager.default.removeItem(at: directory) }
        let destination = directory.appending(path: "brushings.json")
        let archive = StoredBrushingArchive(directory: directory.appending(path: "stored-brushings"))
        let brush = DiscoveredBrush(id: UUID(), name: "Synthetic HE1", rssi: -40)
        let target = try archive.save(ArchiveCheckupFixture.frame, brush: brush, pendingCount: 1,
                                      at: Date(timeIntervalSince1970: 1_800_000_000)).record
        let otherFrame = try XCTUnwrap(Data(base64Encoded: "AQIaAAAAAPFTZQACAPQBgaZaAAAAAAAAAAAAAAAAAAD14ZbP"))
        let other = try archive.save(otherFrame, brush: brush, pendingCount: 2,
                                     at: Date(timeIntervalSince1970: 1_800_000_001)).record
        let checkup = try ArchiveCheckupFixture.checkup()
        let input = directory.appending(path: "offline-checkup.json")
        try checkup.rawReport.write(to: input)

        let model = CoachModel(historyURL: destination)
        XCTAssertTrue(model.addFamilyPerson("Synthetic person"))
        let person = try XCTUnwrap(model.family.people.first)
        model.assignStored(target.id, to: person.id)
        let family = model.family

        do {
            _ = try await model.importStoredCheckup(input, for: other.id)
            XCTFail("A check-up was accepted for an unrelated original.")
        } catch {
            XCTAssertTrue(error.localizedDescription.contains("different original recording"))
            XCTAssertEqual(model.storedHistory, [other, target])
            XCTAssertFalse(model.isImportingStoredCheckup)
        }

        var expected = target
        expected.checkup = checkup
        let imported = try await model.importStoredCheckup(input, for: target.id)
        XCTAssertEqual(imported, expected)
        XCTAssertEqual(imported.checkup?.coveragePercent, 15)
        XCTAssertEqual(model.storedHistory, [other, expected])
        let reopened = CoachModel(historyURL: destination)
        XCTAssertEqual(reopened.storedHistory, [other, expected])
        XCTAssertEqual(reopened.family, family)
        let backup = try PortableHistory.decode(reopened.exportHistory())
        XCTAssertEqual(backup.recordings, reopened.storedHistory)
        XCTAssertEqual(backup.family, family)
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

    @MainActor
    func testRestorePreservesLocalRecordsAndContinuesSavingAfterRestart() async throws {
        let directory = try testDirectory()
        defer { try? FileManager.default.removeItem(at: directory) }
        let destination = directory.appending(path: "brushings.json")
        let localBrush = DiscoveredBrush(id: UUID(), name: "Local Test Brush", rssi: -40)
        var elapsed: TimeInterval = 10
        let model = CoachModel(historyURL: destination, clock: { elapsed },
                               wallTime: { Date(timeIntervalSince1970: 1_750_000_000) })
        XCTAssertTrue(model.addFamilyPerson("Alex"))
        let localPerson = try XCTUnwrap(model.family.people.first)
        model.assignBrush(localBrush.id, to: localPerson.id)
        model.receive(running, from: localBrush)
        elapsed += 34
        model.receive(ended, from: localBrush)
        let localObservation = try XCTUnwrap(model.history.first)
        let oldHistory = try Data(contentsOf: destination)
        let oldFamily = try Data(contentsOf: directory.appending(path: "family.json"))

        let importedPerson = FamilyPerson(id: UUID(), name: "Morgan")
        let incomingBrush = DiscoveredBrush(id: UUID(), name: "Backup Test Brush", rssi: -60)
        let saved = Date(timeIntervalSince1970: 1_700_000_060.25)
        let incomingObservation = BrushingRecord(id: UUID(), brushID: incomingBrush.id, brushName: incomingBrush.name,
                                                   observedStart: saved, motorSeconds: 36, personID: importedPerson.id)
        let draftArchive = StoredBrushingArchive(directory: directory.appending(path: "example-source"))
        let raw = Data([0xfe, 1, 0, 0, 0, 0, 0x7a, 0xf0, 0x3a, 0xa3])
        let incoming = try draftArchive.save(raw, brush: incomingBrush, pendingCount: 2, at: saved).record
        let backup = try PortableHistory.encode(people: [importedPerson], brushAssignments: [incomingBrush.id: importedPerson.id],
                                                 observations: [incomingObservation], recordings: [incoming],
                                                 storedAssignments: [incoming.id: importedPerson.id], warnings: ["Example notice."])
        let file = directory.appending(path: "backup.json")
        try backup.write(to: file)
        let snapshot = try await model.prepareHistoryRestore(file)
        let result = try await model.restoreHistory(snapshot)
        XCTAssertEqual(result.peopleAdded, 1)
        XCTAssertEqual(result.observationsAdded, 1)
        XCTAssertEqual(result.recordingsAdded, 1)
        XCTAssertEqual(model.history, [localObservation, incomingObservation])
        XCTAssertEqual(model.storedHistory, [incoming])
        XCTAssertEqual(try Data(contentsOf: destination), oldHistory)
        XCTAssertEqual(try Data(contentsOf: directory.appending(path: "family.json")), oldFamily)

        let reopened = CoachModel(historyURL: destination, clock: { elapsed },
                                  wallTime: { Date(timeIntervalSince1970: 1_750_000_100) })
        XCTAssertEqual(reopened.history, model.history)
        XCTAssertEqual(reopened.storedHistory.first?.frame, raw)
        XCTAssertEqual(reopened.family.storedAssignments[incoming.id], importedPerson.id)
        XCTAssertEqual(reopened.historyNotices, ["Example notice."])
        XCTAssertTrue(reopened.renameFamilyPerson(importedPerson.id, to: "Morgan R"))
        reopened.assignStored(incoming.id, to: nil)
        let active = directory.appending(path: "history-active.json")
        let activation = try Data(contentsOf: active)
        let repeated = try await reopened.restoreHistory(snapshot)
        XCTAssertEqual(repeated.peopleAdded, 0)
        XCTAssertEqual(repeated.observationsAdded, 0)
        XCTAssertEqual(repeated.recordingsAdded, 0)
        XCTAssertEqual(try Data(contentsOf: active), activation)

        elapsed += 10
        reopened.receive(running, from: incomingBrush)
        elapsed += 41
        reopened.receive(ended, from: incomingBrush)
        let final = CoachModel(historyURL: destination)
        XCTAssertEqual(final.family.displayName(for: importedPerson.id), "Morgan R")
        XCTAssertNil(final.family.storedAssignments[incoming.id])
        XCTAssertEqual(final.historyNotices, ["Example notice."])
        XCTAssertEqual(final.history.first?.motorSeconds, 41)
        XCTAssertEqual(final.history.first?.personID, importedPerson.id)
        XCTAssertEqual(Array(final.history.dropFirst()), [localObservation, incomingObservation])
        XCTAssertEqual(final.storedHistory, [incoming])
        XCTAssertEqual(try Data(contentsOf: destination), oldHistory)
    }

    @MainActor
    func testUnreadableBackupDoesNotChangeExistingHistory() async throws {
        let directory = try testDirectory()
        defer { try? FileManager.default.removeItem(at: directory) }
        let destination = directory.appending(path: "brushings.json")
        let model = CoachModel(historyURL: destination)
        XCTAssertTrue(model.addFamilyPerson("Alex"))
        let original = model.family
        let input = directory.appending(path: "invalid-backup.json")
        try Data("{broken".utf8).write(to: input)
        do {
            _ = try await model.prepareHistoryRestore(input)
            XCTFail("An invalid backup was accepted")
        } catch {
            XCTAssertFalse(model.isRestoringHistory)
            XCTAssertEqual(model.family, original)
            XCTAssertEqual(CoachModel(historyURL: destination).family, original)
        }
    }

    func testSurfaceEstimateClearsOnMotorStopPromptChangeAndStalePackets() throws {
        let model = try SurfaceEstimateModel.decode(surfaceModelJSON(hand: "right"))
        var trial = GuidedSurfaceEstimateTrial(model: model, accelerometerScale: 0.5, gyroscopeScale: 0.25)
        func feed(_ start: Int, _ count: Int, _ prompt: String) {
            for index in start..<(start + count) {
                let tick = UInt16(truncatingIfNeeded: index)
                let packet = Data([UInt8(truncatingIfNeeded: tick), UInt8(tick >> 8), 40, 0]
                                  + Array(repeating: UInt8(0), count: 16))
                trial.feed(packet, at: index * 20, prompt: prompt)
            }
        }
        feed(0, 50, "UpMolLeExt")
        XCTAssertEqual(trial.feedback, .collecting)
        trial.updateMotor(active: true)
        feed(50, 50, "UpMolLeExt")
        XCTAssertEqual(trial.feedback, .estimated("UpIncExt"))
        trial.updateMotor(active: false)
        XCTAssertEqual(trial.feedback, .collecting)
        feed(100, 50, "UpMolLeExt")
        XCTAssertEqual(trial.feedback, .collecting)
        trial.updateMotor(active: true)
        feed(150, 49, "UpMolLeExt")
        trial.advance(to: 3980, prompt: "UpIncExt")
        feed(199, 49, "UpIncExt")
        XCTAssertEqual(trial.feedback, .collecting)
        feed(248, 1, "UpIncExt")
        XCTAssertEqual(trial.feedback, .estimated("UpIncExt"))
        trial.advance(to: 5210, prompt: "UpIncExt")
        XCTAssertEqual(trial.feedback, .estimated("UpIncExt"))
        trial.advance(to: 5211, prompt: "UpIncExt")
        XCTAssertEqual(trial.feedback, .collecting)
    }

    func testImportedSurfaceModelStaysWithSelectedBrushAndInvalidReplacementPreservesIt() throws {
        let directory = try testDirectory()
        defer { try? FileManager.default.removeItem(at: directory) }
        let storeURL = directory.appending(path: "models", directoryHint: .isDirectory)
        let store = SurfaceModelStore(directory: storeURL)
        let source = directory.appending(path: "from-files.json")
        let first = UUID(), second = UUID()
        XCTAssertNil(try store.load(for: first))
        let original = surfaceModelJSON(hand: "right")
        try original.write(to: source)
        XCTAssertEqual(try store.importModel(from: source, for: first).hand, "right")
        XCTAssertNil(try store.load(for: second))
        XCTAssertEqual(try Data(contentsOf: source), original)
        try surfaceModelJSON(hand: "left").write(to: source)
        XCTAssertEqual(try store.importModel(from: source, for: second).hand, "left")
        try Data("{}".utf8).write(to: source)
        XCTAssertThrowsError(try store.importModel(from: source, for: first))
        let reopened = SurfaceModelStore(directory: storeURL)
        XCTAssertEqual(try reopened.load(for: first)?.hand, "right")
        XCTAssertEqual(try reopened.load(for: second)?.hand, "left")
    }

    private func surfaceModelJSON(hand: String) -> Data {
        Data(#"""
        {"format":"hum-local-iphone-zone-model","version":1,"brush_model":"HE1","hand":"\#(hand)",
         "classes":["LoIncExt","UpIncExt"],"min_vote_share":0.65,"min_vote_margin":0.15,
         "trees":[[{"feature":0,"threshold":0,"left":1,"right":2},{"votes":[1,0]},{"votes":[0,1]}]]}
        """#.utf8)
    }

    private func testDirectory() throws -> URL {
        let directory = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: false)
        return directory
    }
}
