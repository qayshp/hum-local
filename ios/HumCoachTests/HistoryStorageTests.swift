import Foundation
import XCTest
@testable import HumCoach

final class HistoryStorageTests: XCTestCase {
    private let manager = FileManager.default

    func testInstallReopensCompleteGenerationAndLeavesPriorHistoryIntact() throws {
        try withStorage { storage, root in
            let original = try snapshot(person: "Legacy fixture")
            let legacy = try storage.active()
            try JSONEncoder().encode(original.observations).write(to: legacy.historyURL)
            try legacy.familyStore.save(original.family)
            let legacyBytes = try Data(contentsOf: legacy.historyURL)
            XCTAssertEqual(legacy.historyURL, storage.legacyHistoryURL)
            XCTAssertEqual(legacy.familyStore.url, root.appending(path: "family.json"))
            XCTAssertEqual(try legacy.loadNotices(), [])

            let restored = try snapshot(person: "Restored fixture")
            let files = try storage.install(restored)
            let reopened = try HistoryStorage(legacyHistoryURL: storage.legacyHistoryURL).active()
            XCTAssertEqual(files.historyURL, reopened.historyURL)
            XCTAssertEqual(reopened.historyURL.lastPathComponent, "sessions.json")
            XCTAssertEqual(try observations(in: reopened), restored.observations)
            XCTAssertEqual(try reopened.familyStore.load(), restored.family)
            let recordings = try reopened.storedArchive.load()
            XCTAssertEqual(recordings.unreadableCount, 0)
            XCTAssertEqual(recordings.records, restored.recordings)
            XCTAssertEqual(try reopened.loadNotices(), restored.warnings)

            var renamed = restored.family
            try renamed.renamePerson(try XCTUnwrap(renamed.people.first).id, to: "New name")
            try reopened.familyStore.save(renamed)
            XCTAssertEqual(try storage.active().familyStore.load(), renamed)

            let newer = try snapshot(person: "Another restored fixture")
            let replaced = try storage.install(newer)
            XCTAssertNotEqual(replaced.historyURL, reopened.historyURL)
            XCTAssertEqual(try storage.active().familyStore.load(), newer.family)
            XCTAssertEqual(try reopened.familyStore.load(), renamed)
            XCTAssertEqual(try Data(contentsOf: legacy.historyURL), legacyBytes)
            XCTAssertEqual(try legacy.familyStore.load(), original.family)
        }
    }

    func testBlockedPointerPublicationLeavesLegacyAuthoritative() throws {
        try withStorage { storage, root in
            let legacyBytes = Data("[]".utf8)
            try legacyBytes.write(to: storage.legacyHistoryURL)
            let generations = root.appending(path: "history-generations", directoryHint: .isDirectory)
            try manager.createDirectory(at: generations, withIntermediateDirectories: false)
            try manager.setAttributes([.posixPermissions: 0o500], ofItemAtPath: root.path)
            defer { try? manager.setAttributes([.posixPermissions: 0o700], ofItemAtPath: root.path) }
            guard !manager.isWritableFile(atPath: root.path) else {
                throw XCTSkip("The test process can write to protected directories.")
            }

            let restored = try snapshot(person: "Synthetic fixture")
            XCTAssertThrowsError(try storage.install(restored))
            let orphans = try manager.contentsOfDirectory(at: generations, includingPropertiesForKeys: nil)
            let staged = try XCTUnwrap(orphans.first)
            XCTAssertEqual(orphans.count, 1)
            let stagedFiles = HistoryFiles(historyURL: staged.appending(path: "sessions.json"), restored: true)
            XCTAssertEqual(try observations(in: stagedFiles), restored.observations)
            XCTAssertEqual(try stagedFiles.storedArchive.load().records, restored.recordings)
            XCTAssertEqual(try storage.active().historyURL, storage.legacyHistoryURL)
            XCTAssertEqual(try Data(contentsOf: storage.legacyHistoryURL), legacyBytes)
        }
    }

    func testIncompleteOrphanIsIgnoredButAnActivatedMissingFileIsRejected() throws {
        try withStorage { storage, root in
            let orphan = root.appending(path: "history-generations").appending(path: UUID().uuidString.lowercased())
            try manager.createDirectory(at: orphan, withIntermediateDirectories: true)
            try Data("[]".utf8).write(to: orphan.appending(path: "sessions.json"))
            XCTAssertEqual(try storage.active().historyURL, storage.legacyHistoryURL)

            let files = try storage.install(snapshot(person: "Synthetic fixture"))
            XCTAssertEqual(try storage.active().historyURL, files.historyURL)
            XCTAssertTrue(manager.fileExists(atPath: orphan.path))
            try manager.removeItem(at: files.familyStore.url)
            XCTAssertThrowsError(try storage.active())
            XCTAssertThrowsError(try storage.install(snapshot(person: "Another fixture")))
            XCTAssertFalse(manager.fileExists(atPath: files.familyStore.url.path))
        }
    }

    func testCorruptPointerDoesNotSilentlySelectLegacyOrAnArbitraryPath() throws {
        try withStorage { storage, root in
            let pointer = root.appending(path: "history-active.json")
            let legacy = Data("[]".utf8)
            try legacy.write(to: storage.legacyHistoryURL)
            for pointerContent in [
                #"{"version":1,"generation":"../"}"#,
                #"{"version":2,"generation":"11111111-1111-4111-8111-111111111111"}"#,
                #"{"version":1,"generation":"11111111-1111-4111-8111-111111111111"}"#,
            ] {
                let invalid = Data(pointerContent.utf8)
                try invalid.write(to: pointer)
                XCTAssertThrowsError(try storage.active())
                XCTAssertThrowsError(try storage.install(snapshot(person: "Synthetic fixture")))
                XCTAssertEqual(try Data(contentsOf: pointer), invalid)
                XCTAssertEqual(try Data(contentsOf: storage.legacyHistoryURL), legacy)
            }
        }
    }

    func testReceiptMismatchPreservesExistingActivation() throws {
        try withStorage { storage, root in
            let valid = try snapshot(person: "Synthetic fixture")
            let authoritative = try storage.install(valid)
            let pointer = root.appending(path: "history-active.json")
            let before = try Data(contentsOf: pointer)
            let invalid = try snapshot(person: "Invalid fixture", sha: String(repeating: "0", count: 64))
            XCTAssertThrowsError(try storage.install(invalid))
            XCTAssertEqual(try Data(contentsOf: pointer), before)
            XCTAssertEqual(try storage.active().historyURL, authoritative.historyURL)
            XCTAssertEqual(try storage.active().storedArchive.load().records, valid.recordings)
        }
    }

    func testRestoreGenerationInstallsVerifiedCheckupWithItsOriginalRecording() throws {
        try withStorage { storage, _ in
            let legacy = try storage.active()
            let brush = DiscoveredBrush(id: UUID(), name: "Archive fixture", rssi: 127, modelCode: 6)
            var receipt = try legacy.storedArchive.save(ArchiveCheckupFixture.frame, brush: brush, pendingCount: 1,
                                                         at: Date(timeIntervalSince1970: 1_800_000_000)).record
            XCTAssertNil(receipt.checkup)
            receipt.checkup = try ArchiveCheckupFixture.checkup()
            let snapshot = PortableHistorySnapshot(family: FamilyProfiles(), observations: [], recordings: [receipt],
                                                   warnings: [])
            let installed = try storage.install(snapshot, replacing: legacy)
            XCTAssertEqual(try storage.active().historyURL, installed.historyURL)
            XCTAssertEqual(try storage.active().storedArchive.load().records, [receipt])
            XCTAssertNil(try legacy.storedArchive.load().records.first?.checkup)
        }
    }

    func testInstallerCannotReplaceHistoryThatWasActivatedAfterItsPreview() throws {
        try withStorage { storage, root in
            let expected = try storage.active()
            let latest = try snapshot(person: "Latest restore")
            let independent = HistoryStorage(legacyHistoryURL: storage.legacyHistoryURL)
            let installed = try independent.install(latest, replacing: expected)
            let pointer = root.appending(path: "history-active.json")
            let before = try Data(contentsOf: pointer)
            XCTAssertThrowsError(try storage.install(snapshot(person: "Older restore"), replacing: expected))
            XCTAssertEqual(try Data(contentsOf: pointer), before)
            XCTAssertEqual(try storage.active().historyURL, installed.historyURL)
            XCTAssertEqual(try storage.active().familyStore.load(), latest.family)
        }
    }

    private func observations(in files: HistoryFiles) throws -> [BrushingRecord] {
        try JSONDecoder().decode([BrushingRecord].self, from: Data(contentsOf: files.historyURL))
    }

    private func snapshot(person: String,
                          sha: String = "37c3a4a9910ef02f0457ef65f26b67bf026f92a1f143a85bd7f8aa4b3fd7d985")
        throws -> PortableHistorySnapshot {
        let brushID = UUID()
        let frame = try XCTUnwrap(Data(base64Encoded: "AQIaAAAAAPFTZQACAPQBgaZaAAAAAAAAAAAAAAAAAAD14ZbP"))
        let receipt = StoredBrushingReceipt(brushID: brushID, brushName: "Synthetic brush",
                                            savedAt: Date(timeIntervalSince1970: 1_700_000_050.375),
                                            pendingCount: 2, sha256: sha, frame: frame)
        var family = FamilyProfiles()
        let owner = try family.addPerson(named: person)
        try family.assignBrush(brushID, to: owner.id)
        try family.assignStored(receipt.id, to: owner.id)
        let observation = BrushingRecord(id: UUID(), brushID: brushID, brushName: receipt.brushName,
                                        observedStart: Date(timeIntervalSince1970: 1_700_000_000.125),
                                        motorSeconds: 35.25, personID: owner.id)
        return PortableHistorySnapshot(family: family, observations: [observation],
                                       recordings: [receipt], warnings: ["Synthetic notice."])
    }

    private func withStorage(_ run: (HistoryStorage, URL) throws -> Void) throws {
        let root = manager.temporaryDirectory.appending(path: UUID().uuidString, directoryHint: .isDirectory)
        try manager.createDirectory(at: root, withIntermediateDirectories: true)
        defer { try? manager.removeItem(at: root) }
        try run(HistoryStorage(legacyHistoryURL: root.appending(path: "sessions.json")), root)
    }
}
