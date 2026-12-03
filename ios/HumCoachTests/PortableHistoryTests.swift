import Foundation
import XCTest
@testable import HumCoach

private enum PortableHistoryFixture {
    static let brush = UUID(uuidString: "32100000-0000-4000-a000-000000000001")!
    static let first = FamilyPerson(id: UUID(uuidString: "abc00000-0000-4000-a000-000000000001")!, name: "Robin")
    static let second = FamilyPerson(id: UUID(uuidString: "abc00000-0000-4000-a000-000000000002")!, name: "Skye")
    static let observationID = UUID(uuidString: "def00000-0000-4000-a000-000000000001")!
    static let classic = Data(base64Encoded: "AQIaAAAAAPFTZQACAPQBgaZaAAAAAAAAAAAAAAAAAAD14ZbP")!
    static let sha = "37c3a4a9910ef02f0457ef65f26b67bf026f92a1f143a85bd7f8aa4b3fd7d985"

    static func observation(id: UUID = observationID, owner: UUID? = first.id, seconds: Double = 35.25,
                            start: Double = 1_700_000_000.125) -> BrushingRecord {
        BrushingRecord(id: id, brushID: brush, brushName: "Test brush", observedStart: Date(timeIntervalSince1970: start),
                       motorSeconds: seconds, personID: owner)
    }

    static func recording(frame: Data = classic, hash: String = sha, count: Int = 1,
                          savedAt: Double = 1_700_000_050.375, model: UInt8? = nil) -> StoredBrushingReceipt {
        StoredBrushingReceipt(brushID: brush, brushName: "Test brush", savedAt: Date(timeIntervalSince1970: savedAt),
                              pendingCount: count, sha256: hash, frame: frame, brushModelCode: model)
    }

    static func export() throws -> Data {
        let saved = recording()
        let unknownFormat = recording(frame: Data(base64Encoded: "CAMHAAAAZXhhbXBsZX0WUvg=")!,
                                      hash: "bfe6c6dfe1af4277fa380d217448542ed9ff2e3c14c9e7756ba075424590c7f7",
                                      count: 2, savedAt: 1_700_000_100.625)
        let unassigned = observation(id: UUID(uuidString: "def00000-0000-4000-a000-000000000002")!,
                                     owner: nil, seconds: 24.75, start: 1_700_000_060.5)
        return try PortableHistory.encode(people: [first, second], brushAssignments: [brush: second.id],
                                          observations: [observation(), unassigned], recordings: [saved, unknownFormat],
                                          storedAssignments: [saved.id: first.id], warnings: ["Synthetic fixture."])
    }
}

final class PortableHistoryTests: XCTestCase {
    private typealias Fixture = PortableHistoryFixture

    func testDecodeRestoresExactOwnershipDatesAndBothOriginalFiles() throws {
        let bytes = try Fixture.export()
        let restored = try PortableHistory.decode(bytes)
        XCTAssertEqual(restored.family.people, [Fixture.first, Fixture.second])
        XCTAssertEqual(restored.family.brushAssignments, [Fixture.brush: Fixture.second.id])
        XCTAssertEqual(restored.family.storedAssignments, [Fixture.recording().id: Fixture.first.id])
        XCTAssertEqual(restored.observations.first, Fixture.observation())
        XCTAssertNil(restored.observations[1].personID)
        XCTAssertEqual(restored.recordings.first, Fixture.recording())
        XCTAssertEqual(restored.recordings[1].frame.base64EncodedString(), "CAMHAAAAZXhhbXBsZX0WUvg=")
        XCTAssertEqual(restored.recordings[1].savedAt.timeIntervalSince1970, 1_700_000_100.625)
        XCTAssertEqual(restored.warnings, ["Synthetic fixture."])
        XCTAssertEqual(try PortableHistory.encode(people: restored.family.people, brushAssignments: restored.family.brushAssignments,
                                                 observations: restored.observations, recordings: restored.recordings,
                                                 storedAssignments: restored.family.storedAssignments, warnings: restored.warnings), bytes)
    }

    func testDecodeRejectsAmbiguousFieldsWrongVersionAndMalformedRows() throws {
        let valid = try Fixture.export()
        let text = try XCTUnwrap(String(data: valid, encoding: .utf8))
        let swaps = [
            ("\"version\":1", "\"version\":2"),
            ("\"version\":1", "\"version\":1.0"),
            ("\"version\":1", "\"version\":true"),
            ("[\"Synthetic fixture.\"]", "[\"Synthetic fixture.\",]"),
            ("[\"Synthetic fixture.\"]}", "[\"Synthetic fixture.\"],}"),
            ("\"version\":1", "\"version\":1,\"vers\\u0069on\":2"),
            ("\"pending_count\":1", "\"pending_count\":1e0"),
            ("\"pending_count\":1", "\"pending_count\":32768"),
            ("\"motor_seconds\":35.25", "\"motor_seconds\":-0.1"),
            ("\"observed_start_unix_s\":1700000000.125", "\"observed_start_unix_s\":253402300800"),
            ("\"warnings\"", "\"missing_warnings\""),
            ("\"brush_id\"", "\"brushId\""),
            ("hum-local-iphone-history", "unrelated-format"),
            ("def00000-0000-4000-a000-000000000002", "def00000-0000-4000-a000-000000000001"),
            ("\"person_id\":\"abc00000-0000-4000-a000-000000000001\"", "\"person_id\":\"ffe00000-0000-4000-a000-000000000008\""),
            (Fixture.sha, String(repeating: "f", count: 64)),
            (Fixture.classic.base64EncodedString(), "******"),
            (Fixture.classic.base64EncodedString(), Data(Fixture.classic.dropLast()).base64EncodedString()),
            ("CAMHAAAAZXhhbXBsZX0WUvg=", "CAMHAAAAZXhhbXBsZX0WUvc="),
        ]
        for (needle,replacement) in swaps {
            XCTAssertTrue(text.contains(needle), needle)
            XCTAssertThrowsError(try PortableHistory.decode(Data(text.replacingOccurrences(of: needle, with: replacement).utf8)), needle)
        }
        let original = try XCTUnwrap(JSONSerialization.jsonObject(with: valid) as? [String: Any])
        for key in ["people", "observations", "recordings", "brush_assignments"] {
            var duplicate = original
            let rows = try XCTUnwrap(duplicate[key] as? [[String: Any]])
            duplicate[key] = rows + [rows[0]]
            XCTAssertThrowsError(try PortableHistory.decode(JSONSerialization.data(withJSONObject: duplicate)), key)
        }
    }

    func testMergePreservesLocalBrushHandoffAndHistoricalOwnershipIncludingUnassigned() throws {
        let remote = try PortableHistory.decode(Fixture.export())
        var localFamily = try FamilyProfiles(people: [Fixture.first, Fixture.second], brushAssignments: [:], storedAssignments: [:])
        try localFamily.renamePerson(Fixture.first.id, to: "Renamed locally")
        let localFile = StoredBrushingReceipt(brushID: Fixture.brush, brushName: "Local brush name",
                                              savedAt: Date(timeIntervalSince1970: 1_700_000_990), pendingCount: 5,
                                              sha256: Fixture.sha, frame: Fixture.classic)
        let localObservation = BrushingRecord(id: Fixture.observationID, brushID: Fixture.brush, brushName: "Local brush name",
                                              observedStart: Fixture.observation().observedStart, motorSeconds: 35.25, personID: nil)
        let local = PortableHistorySnapshot(family: localFamily, observations: [localObservation], recordings: [localFile],
                                            warnings: ["Local warning.", "Synthetic fixture."])
        let newBrush = UUID()
        var incomingFamily = remote.family
        try incomingFamily.assignBrush(newBrush, to: Fixture.first.id)
        let incoming = PortableHistorySnapshot(family: incomingFamily, observations: remote.observations,
                                               recordings: remote.recordings, warnings: ["Synthetic fixture.", "Imported warning."])
        let merged = try PortableHistory.merge(incoming, into: local)
        XCTAssertEqual(merged.family.displayName(for: Fixture.first.id), "Renamed locally")
        XCTAssertNil(merged.family.brushAssignments[Fixture.brush])
        XCTAssertEqual(merged.family.brushAssignments[newBrush], Fixture.first.id)
        XCTAssertNil(merged.family.storedAssignments[localFile.id])
        XCTAssertEqual(merged.observations.first(where: { $0.id == localObservation.id }), localObservation)
        XCTAssertEqual(merged.recordings.first(where: { $0.id == localFile.id }), localFile)
        XCTAssertEqual(merged.observations.count, 2)
        XCTAssertEqual(merged.recordings.count, 2)
        XCTAssertEqual(merged.warnings, ["Local warning.", "Synthetic fixture.", "Imported warning."])
        XCTAssertEqual(try PortableHistory.merge(incoming, into: merged), merged)
        try localFamily.assignBrush(Fixture.brush, to: Fixture.first.id)
        try localFamily.assignStored(localFile.id, to: Fixture.second.id)
        let owned = PortableHistorySnapshot(family: localFamily, observations: [localObservation], recordings: [localFile], warnings: [])
        let ownedResult = try PortableHistory.merge(incoming, into: owned)
        XCTAssertEqual(ownedResult.family.brushAssignments[Fixture.brush], Fixture.first.id)
        XCTAssertEqual(ownedResult.family.storedAssignments[localFile.id], Fixture.second.id)
    }

    func testMergeRejectsConflictingObservationIdentityOrOriginalBytes() throws {
        let local = try PortableHistory.decode(Fixture.export())
        for conflict in [
            Fixture.observation(seconds: 36), Fixture.observation(start: 1_700_000_000.126),
            BrushingRecord(id: Fixture.observationID, brushID: UUID(), brushName: "Other brush",
                           observedStart: Fixture.observation().observedStart, motorSeconds: 35.25),
        ] {
            let incoming = PortableHistorySnapshot(family: local.family, observations: [conflict], recordings: [], warnings: [])
            XCTAssertThrowsError(try PortableHistory.merge(incoming, into: local))
        }
        var bytes = Fixture.classic
        bytes[0] ^= 1
        let collision = PortableHistorySnapshot(family: local.family, observations: [],
                                               recordings: [Fixture.recording(frame: bytes)], warnings: [])
        XCTAssertThrowsError(try PortableHistory.merge(collision, into: local))
    }

    func testPortableModelCodeRoundTripsAndRequiresAnIntegerByteWhenPresent() throws {
        let known = Fixture.recording(model: 6)
        let encoded = try PortableHistory.encode(people: [], brushAssignments: [:], observations: [],
                                                 recordings: [known], storedAssignments: [:], warnings: [])
        XCTAssertEqual(try PortableHistory.decode(encoded).recordings, [known])
        let text = try XCTUnwrap(String(data: encoded, encoding: .utf8))
        let model = "\"brush_model_code\":6"
        XCTAssertTrue(text.contains(model))
        for invalid in ["\"6\"", "6.0", "6e0", "-1", "256", "true"] {
            let changed = text.replacingOccurrences(of: model, with: "\"brush_model_code\":\(invalid)")
            XCTAssertThrowsError(try PortableHistory.decode(Data(changed.utf8)), invalid)
        }
        let modelCodes: [(String, UInt8?)] = [("null", nil), ("255", 255)]
        for (value, modelCode) in modelCodes {
            let changed = text.replacingOccurrences(of: model, with: "\"brush_model_code\":\(value)")
            let restored = try XCTUnwrap(PortableHistory.decode(Data(changed.utf8)).recordings.first)
            XCTAssertEqual(restored.brushModelCode, modelCode)
            XCTAssertEqual(restored.id, known.id)
        }
    }

    func testMergeKeepsLocalOwnershipWhenFillingModelAndRejectsConflictingScores() throws {
        let localRecording = Fixture.recording(frame: ArchiveCheckupFixture.frame, hash: ArchiveCheckupFixture.sha,
                                               count: 4, savedAt: 1_800_000_000)
        var family = FamilyProfiles()
        let person = try family.addPerson(named: "Local assignment")
        try family.assignStored(localRecording.id, to: person.id)
        let local = PortableHistorySnapshot(family: family, observations: [], recordings: [localRecording], warnings: [])
        var incoming = Fixture.recording(frame: localRecording.frame, hash: localRecording.sha256, model: 6)
        incoming.checkup = try ArchiveCheckupFixture.checkup()
        func snapshot(_ receipt: StoredBrushingReceipt) -> PortableHistorySnapshot {
            PortableHistorySnapshot(family: FamilyProfiles(), observations: [], recordings: [receipt], warnings: [])
        }
        let merged = try PortableHistory.merge(snapshot(incoming), into: local)
        var expected = localRecording
        expected.brushModelCode = 6
        expected.checkup = incoming.checkup
        XCTAssertEqual(merged.recordings, [expected])
        XCTAssertEqual(merged.family.storedAssignments[localRecording.id], person.id)
        XCTAssertEqual(try PortableHistory.merge(local, into: merged), merged)

        var batteryModel = localRecording
        batteryModel.brushModelCode = 7
        XCTAssertThrowsError(try PortableHistory.merge(snapshot(batteryModel), into: merged))
        let legacyReport = incoming.checkup
        incoming.brushModelCode = nil
        XCTAssertThrowsError(try PortableHistory.merge(snapshot(incoming), into: snapshot(batteryModel)))
        XCTAssertThrowsError(try PortableHistory.merge(snapshot(batteryModel), into: snapshot(incoming)))
        batteryModel.checkup = legacyReport
        XCTAssertThrowsError(try PortableHistory.encode(people: [], brushAssignments: [:], observations: [],
                                                        recordings: [batteryModel], storedAssignments: [:], warnings: []))
    }

    func testPortableCheckupFillsOnlyTheMatchingReceiptAndPreservesLocalAttribution() throws {
        let original = Fixture.recording(frame: ArchiveCheckupFixture.frame, hash: ArchiveCheckupFixture.sha)
        var scored = original
        scored.checkup = try ArchiveCheckupFixture.checkup()
        let exported = try PortableHistory.encode(people: [Fixture.first, Fixture.second], brushAssignments: [:],
                                                  observations: [], recordings: [scored],
                                                  storedAssignments: [original.id: Fixture.first.id], warnings: [])
        let remote = try PortableHistory.decode(exported)
        XCTAssertEqual(remote.recordings, [scored])
        var family = remote.family
        try family.assignStored(original.id, to: Fixture.second.id)
        let localRecording = Fixture.recording(frame: original.frame, hash: original.sha256, count: 4,
                                               savedAt: 1_800_000_000)
        let local = PortableHistorySnapshot(family: family, observations: [], recordings: [localRecording], warnings: [])
        let merged = try PortableHistory.merge(remote, into: local)
        var expected = localRecording
        expected.checkup = scored.checkup
        XCTAssertEqual(merged.recordings, [expected])
        XCTAssertEqual(merged.family.storedAssignments[original.id], Fixture.second.id)
        XCTAssertEqual(try PortableHistory.merge(remote, into: merged), merged)
        XCTAssertEqual(try PortableHistory.merge(local, into: merged), merged)

        scored.checkup = try ArchiveCheckupFixture.checkup(duration: 15_000)
        let conflicting = PortableHistorySnapshot(family: remote.family, observations: [], recordings: [scored], warnings: [])
        XCTAssertThrowsError(try PortableHistory.merge(conflicting, into: merged))

        var foreign = Fixture.recording()
        foreign.checkup = scored.checkup
        XCTAssertThrowsError(try PortableHistory.encode(people: [], brushAssignments: [:],
                                                         observations: [], recordings: [foreign],
                                                         storedAssignments: [:], warnings: []))
    }

    func testEncoderProducesPortableFixture() throws {
        let encoded = try Fixture.export()
        let value = try XCTUnwrap(JSONSerialization.jsonObject(with: encoded) as? [String: Any])
        XCTAssertEqual(Set(value.keys), ["format", "version", "people", "brush_assignments", "observations", "recordings", "warnings"])
        XCTAssertEqual(value["format"] as? String, "hum-local-iphone-history")
        XCTAssertEqual(value["version"] as? Int, 1)
        XCTAssertEqual(value["warnings"] as? [String], ["Synthetic fixture."])
        let people = try XCTUnwrap(value["people"] as? [[String: String]])
        XCTAssertEqual(people.map { $0["name"] }, ["Robin", "Skye"])
        let assignments = try XCTUnwrap(value["brush_assignments"] as? [[String: String]])
        XCTAssertEqual(assignments, [["brush_id": Fixture.brush.uuidString.lowercased(), "person_id": people[1]["id"]!]])
        let observations = try XCTUnwrap(value["observations"] as? [[String: Any]])
        XCTAssertEqual(observations.count, 2)
        XCTAssertEqual(observations[0]["observed_start_unix_s"] as? Double, 1_700_000_000.125)
        XCTAssertEqual(observations[0]["motor_seconds"] as? Double, 35.25)
        XCTAssertEqual(observations[0]["person_id"] as? String, people[0]["id"])
        XCTAssertNil(observations[1]["person_id"])
        let recordings = try XCTUnwrap(value["recordings"] as? [[String: Any]])
        XCTAssertEqual(recordings.count, 2)
        XCTAssertEqual(recordings[0]["saved_at_unix_s"] as? Double, 1_700_000_050.375)
        XCTAssertEqual(recordings[0]["sha256"] as? String, Fixture.sha)
        XCTAssertEqual(recordings[0]["person_id"] as? String, people[0]["id"])
        let base64 = try XCTUnwrap(recordings[0]["frame_base64"] as? String)
        XCTAssertEqual(Data(base64Encoded: base64), Fixture.classic)
        XCTAssertNil(recordings[1]["person_id"])
        XCTAssertEqual(recordings[1]["frame_base64"] as? String, "CAMHAAAAZXhhbXBsZX0WUvg=")
        let attachment = XCTAttachment(data: encoded, uniformTypeIdentifier: "public.json")
        attachment.name = "synthetic-portable-history.json"
        attachment.lifetime = .keepAlways
        add(attachment)
    }

    func testUnknownOwnersOmittedAndUnavailableFilesReported() throws {
        let record = Fixture.recording()
        let encoded = try PortableHistory.encode(people: [], brushAssignments: [Fixture.brush: Fixture.first.id],
                                                 observations: [Fixture.observation()], recordings: [record],
                                                 storedAssignments: [record.id: Fixture.second.id, "absent": Fixture.first.id],
                                                 warnings: ["Family list unavailable."])
        let value = try XCTUnwrap(JSONSerialization.jsonObject(with: encoded) as? [String: Any])
        let assignments = try XCTUnwrap(value["brush_assignments"] as? [[String: Any]])
        XCTAssertTrue(assignments.isEmpty)
        for key in ["observations", "recordings"] {
            let items = try XCTUnwrap(value[key] as? [[String: Any]])
            XCTAssertEqual(items.count, 1)
            XCTAssertNil(items[0]["person_id"])
        }
        let warnings = try XCTUnwrap(value["warnings"] as? [String])
        XCTAssertEqual(warnings.first, "Family list unavailable.")
        XCTAssertEqual(warnings.count, 3)
    }

    func testRejectsInvalidDatesDurationsIDsFramesAndCounts() {
        func encode(_ people: [FamilyPerson] = [], observations: [BrushingRecord] = [],
                    recordings: [StoredBrushingReceipt] = [], warnings: [String] = []) throws -> Data {
            try PortableHistory.encode(people: people, brushAssignments: [:], observations: observations,
                                       recordings: recordings, storedAssignments: [:], warnings: warnings)
        }
        XCTAssertNoThrow(try encode())
        XCTAssertThrowsError(try encode([Fixture.first, Fixture.first]))
        XCTAssertThrowsError(try encode([FamilyPerson(id: UUID(), name: " ")]))
        XCTAssertThrowsError(try encode(observations: [Fixture.observation(), Fixture.observation()]))
        for duration in [-1, .infinity, .nan] {
            XCTAssertThrowsError(try encode(observations: [Fixture.observation(seconds: duration)]))
        }
        for date in [-62_135_596_801, 253_402_300_800, Double.infinity] {
            XCTAssertThrowsError(try encode(observations: [Fixture.observation(start: date)]))
            XCTAssertThrowsError(try encode(recordings: [Fixture.recording(savedAt: date)]))
        }
        XCTAssertThrowsError(try encode(recordings: [Fixture.recording(), Fixture.recording()]))
        var corrupted = Fixture.classic
        corrupted[0] ^= 1
        for invalid in [Fixture.recording(count: 0), Fixture.recording(count: 32_768),
                        Fixture.recording(hash: String(repeating: "0", count: 64)), Fixture.recording(frame: corrupted),
                        Fixture.recording(frame: Data(repeating: 0, count: 10_251))] {
            XCTAssertThrowsError(try encode(recordings: [invalid]))
        }
        XCTAssertThrowsError(try encode(warnings: [" "]))
    }
}
