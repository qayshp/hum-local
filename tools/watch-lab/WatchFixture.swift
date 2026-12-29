// Called by verify.py with one hash-checked Watch model in a fresh temporary directory.
import CoreData
import Foundation
import SQLite3

struct FixtureFailure: LocalizedError {
    var errorDescription: String?
    init(_ reason: String) { errorDescription = reason }
}

func sqlite(_ location: URL, flags: Int32, statement: String) throws -> [Int] {
    var db: OpaquePointer?
    let opened = sqlite3_open_v2(location.absoluteString, &db, flags | SQLITE_OPEN_URI, nil)
    defer { sqlite3_close(db) }
    guard opened == SQLITE_OK else { throw FixtureFailure("Could not open synthetic probe database") }
    var query: OpaquePointer?
    guard sqlite3_prepare_v2(db, statement, -1, &query, nil) == SQLITE_OK else {
        throw FixtureFailure("Could not prepare synthetic probe database query")
    }
    defer { sqlite3_finalize(query) }
    guard sqlite3_step(query) == SQLITE_ROW else {
        throw FixtureFailure("Synthetic probe database query returned no rows")
    }
    return (0..<sqlite3_column_count(query)).map { Int(sqlite3_column_int64(query, $0)) }
}

let root = URL(fileURLWithPath: FileManager.default.currentDirectoryPath, isDirectory: true)
guard CommandLine.arguments.count == 2, let version = Int(CommandLine.arguments[1]),
      (1...3).contains(version),
      let model = NSManagedObjectModel(contentsOf: root.appendingPathComponent("Watch.mom")) else {
    throw FixtureFailure("Could not load the approved Watch model")
}
let writerURL = root.appendingPathComponent("writer.sqlite")
let pairedURL = root.appendingPathComponent("snapshot.sqlite")
let store = NSPersistentStoreCoordinator(managedObjectModel: model)
let attached = try store.addPersistentStore(
    ofType: NSSQLiteStoreType, configurationName: nil, at: writerURL,
    options: [NSSQLitePragmasOption: ["journal_mode": "WAL", "wal_autocheckpoint": "0"]]
)
let context = NSManagedObjectContext(concurrencyType: .mainQueueConcurrencyType)
context.persistentStoreCoordinator = store

func object(_ name: String) throws -> NSManagedObject {
    guard let entity = model.entitiesByName[name] else { throw FixtureFailure("No entity \(name) in the Watch model") }
    return NSManagedObject(entity: entity, insertInto: context)
}

func put(_ object: NSManagedObject, _ key: String, _ value: Any?) {
    if object.entity.propertiesByName[key] != nil {
        object.setValue(value, forKey: key)
    }
}

func add(_ number: Int) throws {
    let brushing = try object("KLCDBrushing")
    put(brushing, "key", "synthetic-v\(version)-\(number)")
    put(brushing, "duration", NSNumber(value: 87 + number))
    put(brushing, "goalDuration", NSNumber(value: 120))
    put(brushing, "timezoneOffset", NSNumber(value: -28800 + number))
    put(brushing, "isRemoteBrushing", NSNumber(value: number == 1))
    put(brushing, "profileRemoteObjectId", NSNumber(value: number == 2 ? 0 : 5000 + number))
    put(brushing, "accountRemoteObjectId", NSNumber(value: number == 2 ? 0 : 7000 + number))
    if number < 2 {
        let time = Date(timeIntervalSinceReferenceDate: 12345.25 + Double(180 * number))
        put(brushing, "date", time)
        put(brushing, "createdByUserAt", time)
        put(brushing, "endDate", time.addingTimeInterval(100.5))
        put(brushing, "healthKitUUID", UUID(uuidString: "01020304-0506-4708-890a-0b0c0d0e0f0\(number)")!)
        put(brushing, "jsonData", number == 1 ? Data() : Data("{\"synthetic\":\(number)}".utf8))
        let assigned = try object("KLCDAssignableDate")
        put(assigned, "year", NSNumber(value: 2025))
        put(assigned, "month", NSNumber(value: 3))
        put(assigned, "day", NSNumber(value: 9 + number))
        put(brushing, "assignedDate", assigned)
        let profile = try object("KLCDProfile")
        put(profile, "key", "synthetic-owner-\(number)")
        put(profile, "remoteObjectId", NSNumber(value: 8765 + number))
        put(brushing, "profile", profile)
        put(brushing, "toothbrushModel", "HE1")
        put(brushing, "toothbrushSerial", "FictionalFixtureSerial\(number)")
        put(brushing, "toothbrushMacAddress", "02:00:00:00:00:0\(number)")
    }
}

try add(0)
try context.save()
let checkpoint = try sqlite(writerURL, flags: SQLITE_OPEN_READWRITE, statement: "PRAGMA wal_checkpoint(TRUNCATE)")
guard checkpoint.first == 0 else { throw FixtureFailure("Could not checkpoint the synthetic baseline") }
try add(1)
try add(2)
try context.save()

let files = FileManager.default
try files.copyItem(at: writerURL, to: pairedURL)
let wal = URL(fileURLWithPath: writerURL.path + "-wal")
let pairedWal = URL(fileURLWithPath: pairedURL.path + "-wal")
try files.copyItem(at: wal, to: pairedWal)
guard let walSize = try files.attributesOfItem(atPath: pairedWal.path)[.size] as? NSNumber,
      walSize.intValue > 32 else { throw FixtureFailure("The copied WAL has no data frames") }
let immutable = URL(string: pairedURL.absoluteString + "?immutable=1")!
let mainOnly = try sqlite(immutable, flags: SQLITE_OPEN_READONLY, statement: "SELECT count(*) FROM ZKLCDBRUSHING")
guard mainOnly == [1] else { throw FixtureFailure("Expected only the checkpointed row in the SQLite main file") }

context.reset()
let allRows = NSFetchRequest<NSManagedObject>(entityName: "KLCDBrushing")
allRows.sortDescriptors = [NSSortDescriptor(key: "key", ascending: true)]

func field(_ row: NSManagedObject, _ name: String) -> Any {
    guard row.entity.propertiesByName[name] != nil, let value = row.value(forKey: name) else { return NSNull() }
    if let date = value as? Date { return date.timeIntervalSince1970 }
    if let uuid = value as? UUID { return uuid.uuidString.lowercased() }
    if let data = value as? Data { return data.base64EncodedString() }
    return value
}

func join(_ record: NSManagedObject, name: String, fields: [String]) -> Any {
    guard let relation = record.value(forKey: name) as? NSManagedObject else { return NSNull() }
    let declared = Dictionary(uniqueKeysWithValues: fields.map { ($0, field(relation, $0)) })
    var joined = declared
    joined["primaryKey"] = Int(relation.objectID.uriRepresentation().lastPathComponent.dropFirst()) as Any
    return joined
}

let names = [
    "key", "date", "createdByUserAt", "endDate", "duration", "goalDuration", "timezoneOffset",
    "healthKitUUID", "jsonData", "isRemoteBrushing", "toothbrushModel", "profileRemoteObjectId", "accountRemoteObjectId"
]
let allNative = try context.fetch(allRows).map { record in
    var item = Dictionary(uniqueKeysWithValues: names.map { ($0, field(record, $0)) })
    item["assignedDate"] = join(record, name: "assignedDate", fields: ["year", "month", "day"])
    item["profile"] = join(record, name: "profile", fields: ["key", "remoteObjectId"])
    item["primaryKey"] = Int(record.objectID.uriRepresentation().lastPathComponent.dropFirst()) as Any
    return item
}
guard allNative.count == 3 else { throw FixtureFailure("Native Core Data did not refetch all 3 rows") }
let hash = model.entitiesByName["KLCDBrushing"]!.versionHash.map { String(format: "%02x", $0) }.joined()
let evidence: [String: Any] = [
    "native": allNative, "model": version, "model_hash": hash,
    "main_only_rows": mainOnly[0], "wal_bytes": walSize
]
let encoded = try JSONSerialization.data(withJSONObject: evidence, options: [.prettyPrinted, .sortedKeys])
try encoded.write(to: root.appendingPathComponent("native.json"), options: .atomic)
try store.remove(attached)
print("Synthetic model \(version): native rows \(allNative.count), main-file-only rows \(mainOnly[0]), WAL \(walSize) bytes")
