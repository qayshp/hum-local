import Foundation

struct HistoryFiles: Sendable {
    let historyURL: URL
    private let restored: Bool

    init(historyURL: URL, restored: Bool = false) {
        self.historyURL = historyURL
        self.restored = restored
    }

    fileprivate var noticesURL: URL {
        historyURL.deletingLastPathComponent().appending(path: "restore-notices.json")
    }

    var familyStore: FamilyProfileStore {
        FamilyProfileStore(url: historyURL.deletingLastPathComponent().appending(path: "family.json"))
    }

    var storedArchive: StoredBrushingArchive {
        StoredBrushingArchive(directory: historyURL.deletingLastPathComponent().appending(
            path: "stored-brushings", directoryHint: .isDirectory
        ))
    }

    func loadNotices() throws -> [String] {
        guard restored else { return [] }
        return try JSONDecoder().decode([String].self, from: Data(contentsOf: noticesURL))
    }
}

struct HistoryStorage: Sendable {
    let legacyHistoryURL: URL
    private static let activationLock = NSLock()

    private struct Activation: Codable {
        let version: Int
        let generation: UUID
    }

    private enum StorageError: LocalizedError {
        case invalidActivation, incompleteGeneration, conflictingHistoryName, invalidReceipt, staleRestore

        var errorDescription: String? {
            switch self {
            case .invalidActivation: return "The active history pointer could not be verified."
            case .incompleteGeneration: return "The active restored history is missing required files."
            case .conflictingHistoryName: return "The history filename conflicts with a restore file."
            case .invalidReceipt: return "A restored recording could not be saved with its original receipt."
            case .staleRestore: return "The active history changed during restore. Open the backup again."
            }
        }
    }

    private var activationURL: URL {
        legacyHistoryURL.deletingLastPathComponent().appending(path: "history-active.json")
    }

    private var generations: URL {
        legacyHistoryURL.deletingLastPathComponent().appending(path: "history-generations", directoryHint: .isDirectory)
    }

    func active() throws -> HistoryFiles {
        guard let type = try itemType(at: activationURL) else {
            return HistoryFiles(historyURL: legacyHistoryURL)
        }
        guard type == .typeRegular,
              let activation = try? JSONDecoder().decode(Activation.self, from: Data(contentsOf: activationURL)),
              activation.version == 1 else {
            throw StorageError.invalidActivation
        }
        let files = try files(for: activation.generation)
        guard try itemType(at: generations) == .typeDirectory,
              try itemType(at: files.historyURL.deletingLastPathComponent()) == .typeDirectory,
              try itemType(at: files.historyURL) == .typeRegular,
              try itemType(at: files.familyStore.url) == .typeRegular,
              try itemType(at: files.storedArchive.directory) == .typeDirectory,
              try itemType(at: files.noticesURL) == .typeRegular else {
            throw StorageError.incompleteGeneration
        }
        return files
    }

    func install(_ snapshot: PortableHistorySnapshot, replacing expected: HistoryFiles? = nil) throws -> HistoryFiles {
        let prior = try active()
        if let expected, expected.historyURL != prior.historyURL { throw StorageError.staleRestore }
        let generation = UUID()
        let files = try files(for: generation)
        let folder = files.historyURL.deletingLastPathComponent()
        let manager = FileManager.default
        let permissions: [FileAttributeKey: Any] = [.posixPermissions: 0o700]
        try manager.createDirectory(at: generations, withIntermediateDirectories: true, attributes: permissions)
        guard try itemType(at: generations) == .typeDirectory else {
            throw StorageError.incompleteGeneration
        }
        try manager.createDirectory(at: folder, withIntermediateDirectories: false, attributes: permissions)
        let activation: Data
        do {
            let encoder = JSONEncoder()
            try encoder.encode(snapshot.observations).write(to: files.historyURL)
            try files.familyStore.save(snapshot.family)
            try manager.createDirectory(at: files.storedArchive.directory, withIntermediateDirectories: false)
            for receipt in snapshot.recordings {
                let brush = DiscoveredBrush(id: receipt.brushID, name: receipt.brushName, rssi: 127,
                                            modelCode: receipt.brushModelCode)
                let result = try files.storedArchive.save(receipt.frame, brush: brush,
                                                          pendingCount: receipt.pendingCount, at: receipt.savedAt)
                guard result.added else { throw StorageError.invalidReceipt }
                let installed: StoredBrushingReceipt
                if let checkup = receipt.checkup {
                    installed = try files.storedArchive.attach(checkup, to: result.record.id)
                } else {
                    installed = result.record
                }
                guard installed == receipt else { throw StorageError.invalidReceipt }
            }
            try encoder.encode(snapshot.warnings).write(to: files.noticesURL)
            activation = try encoder.encode(Activation(version: 1, generation: generation))
        } catch {
            try? manager.removeItem(at: folder)
            throw error
        }
        // Recheck and commit together. A generation staged by an older installer remains inactive.
        try Self.activationLock.withLock {
            guard try active().historyURL == prior.historyURL else { throw StorageError.staleRestore }
            try activation.write(to: activationURL, options: .atomic)
        }
        return files
    }

    private func files(for generation: UUID) throws -> HistoryFiles {
        let name = legacyHistoryURL.lastPathComponent
        guard !name.isEmpty, name != "/", name != ".", name != "..",
              !["family.json", "stored-brushings", "restore-notices.json"].contains(name.lowercased()) else {
            throw StorageError.conflictingHistoryName
        }
        let folder = generations.appending(path: generation.uuidString.lowercased(), directoryHint: .isDirectory)
        return HistoryFiles(historyURL: folder.appending(path: name), restored: true)
    }

    private func itemType(at location: URL) throws -> FileAttributeType? {
        do {
            let attributes = try FileManager.default.attributesOfItem(atPath: location.path)
            return attributes[.type] as? FileAttributeType
        } catch let error as CocoaError where error.code == .fileReadNoSuchFile || error.code == .fileNoSuchFile {
            return nil
        }
    }
}
