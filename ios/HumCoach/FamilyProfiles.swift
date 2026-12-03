import Foundation

struct FamilyPerson: Codable, Equatable, Identifiable, Sendable {
    let id: UUID
    var name: String
}

private struct FamilyProfileError: LocalizedError {
    let errorDescription: String?
    init(_ message: String) { errorDescription = message }
}

struct FamilyProfiles: Codable, Equatable, Sendable {
    private(set) var people: [FamilyPerson] = []
    private(set) var brushAssignments: [UUID: UUID] = [:]
    private(set) var storedAssignments: [String: UUID] = [:]

    init() {}

    init(people: [FamilyPerson], brushAssignments: [UUID: UUID], storedAssignments: [String: UUID]) throws {
        let ids = Set(people.map(\.id))
        guard ids.count == people.count else { throw FamilyProfileError("The family list has duplicate person IDs.") }
        for person in people { _ = try Self.cleanName(person.name) }
        guard brushAssignments.values.allSatisfy(ids.contains) else {
            throw FamilyProfileError("The family list contains an invalid brush assignment.")
        }
        guard storedAssignments.allSatisfy({ Self.validStoredID($0.key) && ids.contains($0.value) }) else {
            throw FamilyProfileError("The family list contains an invalid recording assignment.")
        }
        self.people = people
        self.brushAssignments = brushAssignments
        self.storedAssignments = storedAssignments
    }

    mutating func addPerson(named name: String) throws -> FamilyPerson {
        let person = FamilyPerson(id: UUID(), name: try Self.cleanName(name))
        people.append(person)
        return person
    }

    mutating func renamePerson(_ id: UUID, to name: String) throws {
        guard let index = people.firstIndex(where: { $0.id == id }) else {
            throw FamilyProfileError("This person is no longer in the family list.")
        }
        people[index].name = try Self.cleanName(name)
    }

    mutating func assignBrush(_ id: UUID, to person: UUID?) throws {
        try checkPerson(person)
        brushAssignments[id] = person
    }

    mutating func assignStored(_ id: String, to person: UUID?) throws {
        guard Self.validStoredID(id) else { throw FamilyProfileError("The saved recording has no valid ID.") }
        try checkPerson(person)
        storedAssignments[id] = person
    }

    func displayName(for id: UUID) -> String? {
        guard let person = people.first(where: { $0.id == id }) else { return nil }
        let matches = people.filter { $0.id != id && $0.name.caseInsensitiveCompare(person.name) == .orderedSame }
        guard !matches.isEmpty else { return person.name }
        let hex = Self.shortIDSource(id)
        let others = matches.map { Self.shortIDSource($0.id) }
        // Extend past eight digits only when two same-name profiles share that prefix.
        var length = 8
        while others.contains(where: { $0.hasPrefix(hex.prefix(length)) }) { length += 1 }
        return "\(person.name) (\(hex.prefix(length)))"
    }

    private static func shortIDSource(_ id: UUID) -> String {
        id.uuidString.replacingOccurrences(of: "-", with: "").lowercased()
    }

    private static func cleanName(_ value: String) throws -> String {
        let name = value.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !name.isEmpty else { throw FamilyProfileError("Enter a name for this person.") }
        return name
    }

    private static func validStoredID(_ id: String) -> Bool {
        !id.isEmpty && id == id.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    private func checkPerson(_ id: UUID?) throws {
        if let id, !people.contains(where: { $0.id == id }) {
            throw FamilyProfileError("This person is no longer in the family list.")
        }
    }

    // String keys keep the on-disk brush map a JSON object. UUIDs are checked on read.
    private struct Saved: Codable {
        let people: [FamilyPerson]
        let brushAssignments: [String: UUID]
        let storedAssignments: [String: UUID]
    }

    init(from decoder: Decoder) throws {
        let saved = try Saved(from: decoder)
        var brushes: [UUID: UUID] = [:]
        for (key, person) in saved.brushAssignments {
            guard let brush = UUID(uuidString: key), brushes.updateValue(person, forKey: brush) == nil else {
                throw FamilyProfileError("The family list contains an invalid brush assignment.")
            }
        }
        try self.init(people: saved.people, brushAssignments: brushes, storedAssignments: saved.storedAssignments)
    }

    func encode(to encoder: Encoder) throws {
        let brushes = Dictionary(uniqueKeysWithValues: brushAssignments.map { ($0.key.uuidString, $0.value) })
        try Saved(people: people, brushAssignments: brushes, storedAssignments: storedAssignments).encode(to: encoder)
    }
}

struct FamilyProfileStore {
    let url: URL

    func load() throws -> FamilyProfiles {
        let data: Data
        do {
            data = try Data(contentsOf: url)
        } catch let error as CocoaError where error.code == .fileReadNoSuchFile || error.code == .fileNoSuchFile {
            return FamilyProfiles()
        }
        return try JSONDecoder().decode(FamilyProfiles.self, from: data)
    }

    func save(_ state: FamilyProfiles) throws {
        let data = try JSONEncoder().encode(state)
        try FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
        try data.write(to: url, options: .atomic)
    }
}
