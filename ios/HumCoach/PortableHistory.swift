import CryptoKit
import Foundation

struct PortableHistorySnapshot: Sendable, Equatable {
    let family: FamilyProfiles
    let observations: [BrushingRecord]
    let recordings: [StoredBrushingReceipt]
    let warnings: [String]
}

struct PortableHistory {
    static let maximumBytes = 128 * 1024 * 1024
    private static let format = "hum-local-iphone-history"

    private struct ExportError: LocalizedError {
        let errorDescription: String?
        init(_ message: String) { errorDescription = message }
    }

    private struct Person: Codable { let id, name: String }
    private struct Assignment: Codable {
        let brushId, personId: String
        enum CodingKeys: String, CodingKey { case brushId = "brush_id", personId = "person_id" }
    }
    private struct Observation: Codable {
        let id, brushId, brushName: String
        let observedStartUnixS, motorSeconds: Double
        let personId: String?
        enum CodingKeys: String, CodingKey {
            case id, brushId = "brush_id", brushName = "brush_name", observedStartUnixS = "observed_start_unix_s"
            case motorSeconds = "motor_seconds", personId = "person_id"
        }
    }
    private struct Recording: Codable {
        let brushId, brushName: String
        let brushModelCode: UInt8?
        let savedAtUnixS: Double
        let pendingCount: Int
        let sha256, frameBase64: String
        let personId: String?
        let checkup: StoredCheckup?
        enum CodingKeys: String, CodingKey {
            case brushId = "brush_id", brushName = "brush_name", savedAtUnixS = "saved_at_unix_s"
            case brushModelCode = "brush_model_code"
            case pendingCount = "pending_count", sha256, frameBase64 = "frame_base64", personId = "person_id"
            case checkup
        }
    }
    private struct Document: Codable {
        let format: String
        let version: Int
        let people: [Person]
        let brushAssignments: [Assignment]
        let observations: [Observation]
        let recordings: [Recording]
        let warnings: [String]
        enum CodingKeys: String, CodingKey {
            case format, version, people, brushAssignments = "brush_assignments", observations, recordings, warnings
        }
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
            if let checkup = row.checkup {
                try reserve(4 * ((checkup.rawReport.count + 2) / 3))
            }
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
            try row.checkup?.validate(for: row)
            return Recording(brushId: uuid(row.brushID), brushName: row.brushName,
                             brushModelCode: row.brushModelCode,
                             savedAtUnixS: try unixSeconds(row.savedAt), pendingCount: row.pendingCount,
                             sha256: digest, frameBase64: row.frame.base64EncodedString(),
                             personId: owner(storedAssignments[row.id]), checkup: row.checkup)
        }
        var notes = warnings
        if missingOwner {
            notes.append("Some ownership assignments were omitted because their family profiles were unavailable.")
        }
        if storedAssignments.keys.contains(where: { !recordingIDs.contains($0) }) {
            notes.append("Some saved recording assignments refer to files missing from this export.")
        }
        let document = Document(format: format, version: 1, people: people.map { Person(id: uuid($0.id), name: $0.name) },
                                brushAssignments: assignments, observations: sessions, recordings: files, warnings: notes)
        let encoder = JSONEncoder()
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
        try checkTimestamp(value)
        return value
    }

    private static func checkTimestamp(_ value: Double) throws {
        // Interoperable UTC Gregorian years 1 through 9999.
        guard value.isFinite, value >= -62_135_596_800, value < 253_402_300_800 else {
            throw ExportError("A brushing has a date outside the portable calendar range.")
        }
    }

    // Foundation accepts repeated keys, trailing commas and 1.0 for Int.
    // Check those wire distinctions after typed JSON decoding.
    private static func checkJSONFields(_ data: Data) throws {
        enum Role { case root, recordings, recording, other }
        struct Scope { let role: Role; var keys = Set<String>() }
        try data.withUnsafeBytes { raw in
            let bytes = raw.bindMemory(to: UInt8.self)
            func skipSpace(_ offset: Int) -> Int {
                var i = offset
                while i < bytes.count {
                    switch bytes[i] {
                    case 9, 10, 13, 32: i += 1
                    default: return i
                    }
                }
                return i
            }
            var scopes: [Scope] = []
            var lastKey: String?
            var i = 0
            while i < bytes.count {
                switch bytes[i] {
                case 0: throw ExportError("The portable file must contain UTF-8 JSON.")
                case 123: // {
                    let role: Role = scopes.isEmpty ? .root : (scopes.last?.role == .recordings ? .recording : .other)
                    scopes.append(Scope(role: role))
                    lastKey = nil
                case 91: // [
                    let role: Role = scopes.last?.role == .root && lastKey == "recordings" ? .recordings : .other
                    scopes.append(Scope(role: role))
                    lastKey = nil
                case 125, 93: // } ]
                    guard !scopes.isEmpty else { throw ExportError("The portable JSON structure is incomplete.") }
                    scopes.removeLast()
                    lastKey = nil
                case 44: // ,
                    let next = skipSpace(i + 1)
                    guard next < bytes.count && bytes[next] != 125 && bytes[next] != 93 else {
                        throw ExportError("The portable JSON ends a list or object with a trailing comma.")
                    }
                    lastKey = nil
                case 34: // A validated JSON string. Only object keys are followed by a colon.
                    let start = i
                    var escaped = false
                    i += 1
                    while i < bytes.count && bytes[i] != 34 {
                        if bytes[i] == 92 { escaped = true; i += 1 }
                        i += 1
                    }
                    let colon = skipSpace(i + 1)
                    if colon < bytes.count && bytes[colon] == 58 && !scopes.isEmpty {
                        let key = escaped
                            ? try JSONDecoder().decode(String.self, from: Data(bytes[start...i]))
                            : String(decoding: bytes[(start + 1)..<i], as: UTF8.self)
                        let n = scopes.count - 1
                        guard scopes[n].keys.insert(key).inserted else { throw ExportError("The export repeats a JSON field.") }
                        lastKey = key
                        let checkModel = scopes[n].role == .recording && key == "brush_model_code"
                        let checkCount = scopes[n].role == .recording && key == "pending_count"
                        if checkModel || checkCount || (scopes[n].role == .root && key == "version") {
                            var end = skipSpace(colon + 1)
                            if checkModel, end + 4 <= bytes.count,
                               bytes[end..<(end + 4)].elementsEqual([110, 117, 108, 108]) {
                                end += 4 // null is equivalent to an omitted model.
                            } else {
                                if end < bytes.count && bytes[end] == 45 { end += 1 }
                                while end < bytes.count && (48...57).contains(bytes[end]) { end += 1 }
                            }
                            end = skipSpace(end)
                            guard end < bytes.count && (bytes[end] == 44 || bytes[end] == 125) else {
                                throw ExportError(checkModel ? "A brush model code must be a JSON integer or null."
                                    : "The format version and pending counts must be JSON integers.")
                            }
                        }
                    }
                default: break
                }
                i += 1
            }
        }
    }

    static func decode(_ data: Data) throws -> PortableHistorySnapshot {
        guard data.count <= maximumBytes else { throw ExportError("The portable history exceeds 128 MiB.") }
        let document = try JSONDecoder().decode(Document.self, from: data)
        guard document.format == format, document.version == 1 else {
            throw ExportError("Select a version 1 Hum Coach iPhone history export.")
        }
        try checkJSONFields(data)
        guard document.warnings.allSatisfy(hasName) else { throw ExportError("An export warning has no text.") }
        func id(_ text: String) throws -> UUID {
            guard text.utf8.count == 36, let value = UUID(uuidString: text),
                  uuid(value) == text.lowercased() else { throw ExportError("The export contains an invalid UUID.") }
            return value
        }
        let people = try document.people.map { FamilyPerson(id: try id($0.id), name: $0.name) }
        let personIDs = Set(people.map(\.id))
        func owner(_ text: String) throws -> UUID {
            let value = try id(text)
            guard personIDs.contains(value) else { throw ExportError("An assignment refers to a missing person.") }
            return value
        }
        var brushes: [UUID: UUID] = [:]
        for row in document.brushAssignments {
            let brush = try id(row.brushId)
            guard brushes[brush] == nil else { throw ExportError("The export contains duplicate brush assignments.") }
            brushes[brush] = try owner(row.personId)
        }
        var seenObservations = Set<UUID>()
        let sessions = try document.observations.map { row in
            let identity = try id(row.id)
            guard seenObservations.insert(identity).inserted else {
                throw ExportError("The export contains duplicate observation IDs.")
            }
            guard hasName(row.brushName), row.motorSeconds.isFinite, row.motorSeconds >= 0 else {
                throw ExportError("An observation contains an invalid brush name or duration.")
            }
            try checkTimestamp(row.observedStartUnixS)
            return BrushingRecord(id: identity, brushID: try id(row.brushId), brushName: row.brushName,
                                  observedStart: Date(timeIntervalSince1970: row.observedStartUnixS),
                                  motorSeconds: row.motorSeconds, personID: try row.personId.map(owner))
        }
        var seenRecordings = Set<String>()
        var stored: [String: UUID] = [:]
        let receipts = try document.recordings.map { row in
            guard hasName(row.brushName), (1...Int(Int16.max)).contains(row.pendingCount),
                  row.frameBase64.utf8.count <= 4 * ((10_250 + 2) / 3),
                  let bytes = Data(base64Encoded: row.frameBase64), bytes.base64EncodedString() == row.frameBase64,
                  isVerifiedStoredFrame(bytes) else {
                throw ExportError("A saved recording has an invalid name, count, Base64 value, length or CRC.")
            }
            let digest = SHA256.hash(data: bytes).map { String(format: "%02x", $0) }.joined()
            guard row.sha256.utf8.count == 64, row.sha256.lowercased() == digest else {
                throw ExportError("A stored brushing failed its SHA-256 check.")
            }
            try checkTimestamp(row.savedAtUnixS)
            let receipt = StoredBrushingReceipt(brushID: try id(row.brushId), brushName: row.brushName,
                                                savedAt: Date(timeIntervalSince1970: row.savedAtUnixS),
                                                pendingCount: row.pendingCount, sha256: digest, frame: bytes,
                                                brushModelCode: row.brushModelCode,
                                                checkup: row.checkup)
            try receipt.checkup?.validate(for: receipt)
            guard seenRecordings.insert(receipt.id).inserted else {
                throw ExportError("The export contains duplicate recordings for the same brush.")
            }
            stored[receipt.id] = try row.personId.map(owner)
            return receipt
        }
        let family = try FamilyProfiles(people: people, brushAssignments: brushes, storedAssignments: stored)
        return PortableHistorySnapshot(family: family, observations: sessions, recordings: receipts, warnings: document.warnings)
    }

    static func merge(_ incoming: PortableHistorySnapshot, into current: PortableHistorySnapshot) throws -> PortableHistorySnapshot {
        var people = current.family.people
        var personIDs = Set(people.map(\.id))
        for person in incoming.family.people where personIDs.insert(person.id).inserted { people.append(person) }
        var knownBrushes = Set(current.observations.map(\.brushID))
        knownBrushes.formUnion(current.recordings.map(\.brushID))
        var brushes = current.family.brushAssignments
        for (brush, person) in incoming.family.brushAssignments where brushes[brush] == nil && !knownBrushes.contains(brush) {
            brushes[brush] = person
        }

        var observations: [UUID: BrushingRecord] = [:]
        for row in current.observations {
            guard observations.updateValue(row, forKey: row.id) == nil else {
                throw ExportError("The local history contains duplicate observation IDs.")
            }
        }
        for row in incoming.observations {
            if let existing = observations[row.id] {
                guard row.brushID == existing.brushID, row.motorSeconds == existing.motorSeconds,
                      row.observedStart.timeIntervalSince1970 == existing.observedStart.timeIntervalSince1970 else {
                    throw ExportError("An observation ID refers to conflicting brush or timing information.")
                }
            } else { observations[row.id] = row }
        }
        var recordings: [String: StoredBrushingReceipt] = [:]
        for row in current.recordings {
            try row.checkup?.validate(for: row)
            guard recordings.updateValue(row, forKey: row.id) == nil else {
                throw ExportError("The local history contains duplicate recordings for the same brush.")
            }
        }
        var stored = current.family.storedAssignments
        for row in incoming.recordings {
            try row.checkup?.validate(for: row)
            if var existing = recordings[row.id] {
                guard existing.frame == row.frame else { throw ExportError("A saved recording has conflicting original bytes.") }
                if let localModel = existing.brushModelCode, let incomingModel = row.brushModelCode, localModel != incomingModel {
                    throw ExportError("A saved recording has conflicting brush model codes.")
                }
                existing.brushModelCode = existing.brushModelCode ?? row.brushModelCode
                if let incomingCheckup = row.checkup {
                    if let localCheckup = existing.checkup, localCheckup != incomingCheckup {
                        throw ExportError("A saved recording has conflicting check-ups.")
                    }
                    existing.checkup = incomingCheckup
                }
                try existing.checkup?.validate(for: existing)
                recordings[row.id] = existing
            } else {
                recordings[row.id] = row
                if stored[row.id] == nil { stored[row.id] = incoming.family.storedAssignments[row.id] }
            }
        }
        let family = try FamilyProfiles(people: people, brushAssignments: brushes, storedAssignments: stored)
        var seenWarnings = Set<String>()
        return PortableHistorySnapshot(
            family: family,
            observations: observations.values.sorted {
                $0.observedStart == $1.observedStart ? $0.id.uuidString < $1.id.uuidString : $0.observedStart > $1.observedStart
            },
            recordings: recordings.values.sorted { $0.savedAt == $1.savedAt ? $0.id < $1.id : $0.savedAt > $1.savedAt },
            warnings: (current.warnings + incoming.warnings).filter { seenWarnings.insert($0).inserted })
    }
}
