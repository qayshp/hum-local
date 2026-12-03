import CryptoKit
import Foundation

struct PortableHistory {
    private static let maximumBytes = 128 * 1024 * 1024

    private struct ExportError: LocalizedError {
        let errorDescription: String?
        init(_ message: String) { errorDescription = message }
    }

    private struct Person: Encodable { let id, name: String }
    private struct Assignment: Encodable { let brushId, personId: String }
    private struct Observation: Encodable {
        let id, brushId, brushName: String
        let observedStartUnixS, motorSeconds: Double
        let personId: String?
    }
    private struct Recording: Encodable {
        let brushId, brushName: String
        let savedAtUnixS: Double
        let pendingCount: Int
        let sha256, frameBase64: String
        let personId: String?
    }
    private struct Document: Encodable {
        let format = "hum-local-iphone-history"
        let version = 1
        let people: [Person]
        let brushAssignments: [Assignment]
        let observations: [Observation]
        let recordings: [Recording]
        let warnings: [String]
    }

    static func encode(people: [FamilyPerson], brushAssignments: [UUID: UUID],
                       observations: [BrushingRecord], recordings: [StoredBrushingReceipt],
                       storedAssignments: [String: UUID], warnings: [String]) throws -> Data {
        guard warnings.allSatisfy(hasName) else { throw ExportError("An export warning has no text.") }
        // Reject inputs that already exceed the importer's limit before creating Base64 strings.
        // These are lower bounds. The final check includes JSON escaping, keys and punctuation.
        var remaining = maximumBytes
        func reserve(_ bytes: Int) throws {
            guard bytes <= remaining else { throw ExportError("The portable history exceeds 128 MiB.") }
            remaining -= bytes
        }
        for note in warnings { try reserve(note.utf8.count) }
        for person in people {
            try reserve(person.name.utf8.count)
            try reserve(36)
        }
        for row in observations {
            try reserve(row.brushName.utf8.count)
            try reserve(72)
        }
        for row in recordings {
            guard row.frame.count <= 10_250 else { throw ExportError("A stored brushing exceeds the frame size limit.") }
            try reserve(row.brushName.utf8.count)
            try reserve(36 + 64 + 4 * ((row.frame.count + 2) / 3))
        }
        let knownPeople = Set(people.map(\.id))
        guard knownPeople.count == people.count, people.allSatisfy({ hasName($0.name) }) else {
            throw ExportError("The family list has a missing name or a duplicate person ID.")
        }
        guard Set(observations.map(\.id)).count == observations.count else {
            throw ExportError("The observed history has duplicate observation IDs.")
        }
        let recordingIDs = Set(recordings.map(\.id))
        guard recordingIDs.count == recordings.count else {
            throw ExportError("The stored history contains the same brush and file more than once.")
        }

        var missingOwner = false
        func owner(_ id: UUID?) -> String? {
            guard let id else { return nil }
            guard knownPeople.contains(id) else { missingOwner = true; return nil }
            return uuid(id)
        }
        let assignments = brushAssignments.compactMap { brush, person -> Assignment? in
            guard let personId = owner(person) else { return nil }
            return Assignment(brushId: uuid(brush), personId: personId)
        }.sorted { $0.brushId < $1.brushId }

        let sessions = try observations.map { row in
            guard row.motorSeconds.isFinite, row.motorSeconds >= 0, hasName(row.brushName) else {
                throw ExportError("An observed brushing has an invalid duration or brush name.")
            }
            return Observation(id: uuid(row.id), brushId: uuid(row.brushID), brushName: row.brushName,
                               observedStartUnixS: try unixSeconds(row.observedStart), motorSeconds: row.motorSeconds,
                               personId: owner(row.personID))
        }
        let files = try recordings.map { row in
            // The BLE count is signed 16-bit. The frame validator checks the declared size and CRC.
            guard (1...Int(Int16.max)).contains(row.pendingCount), hasName(row.brushName),
                  isVerifiedStoredFrame(row.frame) else {
                throw ExportError("A stored brushing has an invalid pending count, brush name or frame.")
            }
            let digest = SHA256.hash(data: row.frame).map { String(format: "%02x", $0) }.joined()
            guard digest == row.sha256 else { throw ExportError("A stored brushing failed its SHA-256 check.") }
            return Recording(brushId: uuid(row.brushID), brushName: row.brushName,
                             savedAtUnixS: try unixSeconds(row.savedAt), pendingCount: row.pendingCount,
                             sha256: digest, frameBase64: row.frame.base64EncodedString(),
                             personId: owner(storedAssignments[row.id]))
        }
        var notes = warnings
        if missingOwner {
            notes.append("Some ownership assignments were omitted because their family profiles were unavailable.")
        }
        if storedAssignments.keys.contains(where: { !recordingIDs.contains($0) }) {
            notes.append("Some saved recording assignments refer to files missing from this export.")
        }
        let document = Document(people: people.map { Person(id: uuid($0.id), name: $0.name) },
                                brushAssignments: assignments, observations: sessions, recordings: files, warnings: notes)
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        encoder.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
        let data = try encoder.encode(document)
        guard data.count <= maximumBytes else { throw ExportError("The portable history exceeds 128 MiB.") }
        return data
    }

    private static func uuid(_ id: UUID) -> String { id.uuidString.lowercased() }

    private static func hasName(_ name: String) -> Bool {
        !name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
    }

    private static func unixSeconds(_ date: Date) throws -> Double {
        let value = date.timeIntervalSince1970
        // Interoperable UTC Gregorian years 1 through 9999.
        guard value.isFinite, value >= -62_135_596_800, value < 253_402_300_800 else {
            throw ExportError("A brushing has a date outside the portable calendar range.")
        }
        return value
    }
}
