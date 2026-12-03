import Foundation
import XCTest
@testable import HumCoach

final class FamilyProfileStoreTests: XCTestCase {
    private let directory = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
    private var store: FamilyProfileStore { FamilyProfileStore(url: directory.appending(path: "family.json")) }

    override func tearDownWithError() throws {
        if FileManager.default.fileExists(atPath: directory.path) {
            try FileManager.default.removeItem(at: directory)
        }
        try super.tearDownWithError()
    }

    func testBrushHandoffAndRenamePreserveTheOwnerOfASavedRecording() throws {
        var family = try store.load()
        XCTAssertEqual(family, FamilyProfiles())
        XCTAssertFalse(FileManager.default.fileExists(atPath: store.url.path))
        let alex = try family.addPerson(named: "  Alex  ")
        let sam = try family.addPerson(named: "Sam")
        XCTAssertEqual(alex.name, "Alex")
        let brush = UUID()
        try family.assignBrush(brush, to: alex.id)
        try family.assignStored("record-a", to: alex.id)
        try store.save(family)

        var reopened = try store.load()
        XCTAssertEqual(reopened, family)
        try reopened.assignBrush(brush, to: sam.id)
        try reopened.renamePerson(alex.id, to: "Alexandra")
        try store.save(reopened)
        let handedOff = try store.load()
        XCTAssertEqual(handedOff, reopened)
        XCTAssertEqual(handedOff.displayName(for: alex.id), "Alexandra")
        XCTAssertEqual(handedOff.brushAssignments[brush], sam.id)
        XCTAssertEqual(handedOff.storedAssignments["record-a"], alex.id)
        XCTAssertNil(handedOff.storedAssignments["record-b"])

        try reopened.assignStored("record-a", to: nil)
        XCTAssertEqual(reopened.brushAssignments[brush], sam.id)
        try reopened.assignBrush(brush, to: nil)
        try store.save(reopened)
        XCTAssertEqual(try store.load(), reopened)
        XCTAssertTrue(reopened.brushAssignments.isEmpty)
        XCTAssertTrue(reopened.storedAssignments.isEmpty)
    }

    func testCaseInsensitiveNamesGetStableDistinctLabelsEvenForSharedShortPrefixes() throws {
        let first = UUID(uuidString: "aaaaaaaa-1234-4000-b000-000000000001")!
        let second = UUID(uuidString: "aaaaaaaa-2345-4000-b000-000000000002")!
        let payload = try JSONSerialization.data(withJSONObject: [
            "people": [["id": first.uuidString, "name": "Blue"], ["id": second.uuidString, "name": "blue"]],
            "brushAssignments": [:], "storedAssignments": [:],
        ])
        var family = try JSONDecoder().decode(FamilyProfiles.self, from: payload)
        let third = try family.addPerson(named: "Blueberry")
        XCTAssertEqual(family.displayName(for: first), "Blue (aaaaaaaa1)")
        XCTAssertEqual(family.displayName(for: second), "blue (aaaaaaaa2)")
        XCTAssertEqual(family.displayName(for: third.id), "Blueberry")
        try store.save(family)
        let reopened = try store.load()
        XCTAssertEqual(reopened.displayName(for: second), family.displayName(for: second))
        try family.renamePerson(second, to: "Green")
        XCTAssertEqual(family.displayName(for: first), "Blue")
        XCTAssertEqual(family.displayName(for: second), "Green")
    }

    func testInvalidEditsLeaveStateIntact() throws {
        var family = FamilyProfiles()
        let person = try family.addPerson(named: "Rae")
        let original = family
        let unknown = UUID()
        XCTAssertThrowsError(try family.addPerson(named: " \n\t"))
        XCTAssertThrowsError(try family.renamePerson(person.id, to: ""))
        XCTAssertThrowsError(try family.renamePerson(unknown, to: "New name"))
        XCTAssertThrowsError(try family.assignBrush(UUID(), to: unknown))
        XCTAssertThrowsError(try family.assignStored("record-one", to: unknown))
        XCTAssertThrowsError(try family.assignStored(" ", to: person.id))
        XCTAssertNil(family.displayName(for: unknown))
        XCTAssertEqual(family, original)
    }

    func testCorruptAndInconsistentStoresThrowAndPreserveOriginalBytes() throws {
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let person = UUID().uuidString
        let missingPerson = UUID().uuidString
        let brush = "AAAAAAAA-1111-4222-8333-444444444444"
        let member = ["id": person, "name": "Sam"]
        let invalid: [[String: Any]] = [
            [:],
            ["people": [member, member], "brushAssignments": [:], "storedAssignments": [:]],
            ["people": [["id": person, "name": " "]], "brushAssignments": [:], "storedAssignments": [:]],
            ["people": [member], "brushAssignments": [brush: missingPerson], "storedAssignments": [:]],
            ["people": [member], "brushAssignments": ["invalid": person], "storedAssignments": [:]],
            ["people": [member], "brushAssignments": [brush: person, brush.lowercased(): person], "storedAssignments": [:]],
            ["people": [member], "brushAssignments": [:], "storedAssignments": ["record-a": missingPerson]],
            ["people": [member], "brushAssignments": [:], "storedAssignments": ["": person]],
        ]
        let documents = try invalid.map { try JSONSerialization.data(withJSONObject: $0) } + [Data([0xff])]
        for data in documents {
            try data.write(to: store.url)
            XCTAssertThrowsError(try store.load())
            XCTAssertEqual(try Data(contentsOf: store.url), data)
        }
    }
}
