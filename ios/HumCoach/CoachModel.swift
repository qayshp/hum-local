import Foundation
import Observation

struct BrushingRecord: Codable, Equatable, Identifiable {
    let id: UUID
    let brushID: UUID
    let brushName: String
    let observedStart: Date
    let motorSeconds: TimeInterval
    var personID: UUID?
}

@MainActor
@Observable
final class CoachModel {
    let connection: BrushConnection
    private(set) var timer = CoachTimer()
    private(set) var history: [BrushingRecord] = []
    private(set) var historyError: String?
    private(set) var storedHistory: [StoredBrushingReceipt] = []
    private(set) var storedArchiveError: String?
    private(set) var family = FamilyProfiles()
    private(set) var familyError: String?
    private(set) var brushDetails: BrushDetails?
    private(set) var detailsMessage: String?
    private(set) var storedMessage: String?
    private(set) var isReadingStored = false
    private(set) var isPractice = false
    private(set) var isDemoRunning = false

    private let historyURL: URL
    private let storedArchive: StoredBrushingArchive
    private let familyStore: FamilyProfileStore
    private let clock: () -> TimeInterval
    private let wallTime: () -> Date
    private var start: Date?
    private var brushAtStart: DiscoveredBrush?
    private var personAtStart: UUID?
    private var canSaveHistory = true
    private var canSaveFamily = true
    private var motorInterruptedFileRead = false
    private var demoOrigin: TimeInterval = 0
    private var nextDemoChange = 0
    private enum DetailsOperation { case reading, syncingClock }
    private var detailsOperation: DetailsOperation?
    // Eight times real speed, with a 1.5-second pause after 40 seconds of simulated motor time.
    private let demoChanges: [(TimeInterval, MotorStatus)] = [
        (40, MotorStatus(sessionActive: true, motorOn: false)),
        (52, MotorStatus(sessionActive: true, motorOn: true)),
        (132, MotorStatus(sessionActive: false, motorOn: false)),
    ]

    init(
        historyURL: URL? = nil,
        clock: @escaping () -> TimeInterval = { ProcessInfo.processInfo.systemUptime },
        wallTime: @escaping () -> Date = Date.init
    ) {
        self.connection = BrushConnection()
        let location = historyURL ?? URL.applicationSupportDirectory.appending(path: "brushings.json")
        self.historyURL = location
        let folder = location.deletingLastPathComponent()
        self.storedArchive = StoredBrushingArchive(directory: folder
            .appending(path: "stored-brushings", directoryHint: .isDirectory))
        self.familyStore = FamilyProfileStore(url: folder.appending(path: "family.json"))
        self.clock = clock
        self.wallTime = wallTime
        loadHistory()
        loadStoredArchive()
        loadFamily()
        connection.onPacket = { [weak self] data in
            guard let self, self.connection.state == .ready, let brush = self.connection.connectedBrush else { return }
            self.receive(data, from: brush)
        }
        connection.onDisconnect = { [weak self] in
            self?.endObservation()
            self?.brushDetails = nil
            self?.detailsMessage = nil
        }
    }

    func scan() {
        guard !isReadingStored, detailsOperation == nil else { return }
        storedMessage = nil
        resetTiming()
        connection.scan()
    }

    func connect(_ id: UUID) {
        guard !isReadingStored, detailsOperation == nil else { return }
        storedMessage = nil
        resetTiming()
        connection.connect(id)
    }

    func disconnect() {
        endObservation()
        connection.disconnect()
    }

    func receive(_ data: Data, from brush: DiscoveredBrush) {
        guard !isPractice, let status = MotorStatus.decode(data) else { return }
        if isReadingStored {
            if (status.sessionActive || status.motorOn) && !motorInterruptedFileRead {
                motorInterruptedFileRead = true
                connection.disconnect()
            }
            return
        }
        let previous = timer.phase
        timer.receive(status, at: clock())
        if timer.phase == .running && (previous == .idle || previous == .ended || previous == .interrupted) {
            start = wallTime()
            brushAtStart = brush
            personAtStart = family.brushAssignments[brush.id]
        }
        if timer.phase == .ended && previous != .ended {
            if let start, let brushAtStart, brushAtStart.id == brush.id, timer.elapsed > 0 {
                let record = BrushingRecord(id: UUID(), brushID: brush.id, brushName: brush.name,
                                            observedStart: start, motorSeconds: timer.elapsed,
                                            personID: personAtStart)
                history.insert(record, at: 0)
                _ = saveHistory(history)
            }
            start = nil
            brushAtStart = nil
            personAtStart = nil
        }
    }

    func startDemo() {
        guard !isReadingStored, detailsOperation == nil else { return }
        resetTiming()
        isPractice = true
        isDemoRunning = true
        demoOrigin = clock()
        nextDemoChange = 0
        timer.receive(MotorStatus(sessionActive: true, motorOn: true), at: 0)
    }

    func stopDemo() {
        guard isDemoRunning else { return }
        tick()
        if isDemoRunning {
            timer.disconnect(at: max(0, (clock() - demoOrigin) * 8))
            isDemoRunning = false
        }
    }

    func pauseForBackground() {
        stopDemo()
        disconnect()
    }

    func tick() {
        if isDemoRunning {
            let elapsed = max(0, (clock() - demoOrigin) * 8)
            while nextDemoChange < demoChanges.count, demoChanges[nextDemoChange].0 <= elapsed {
                let (time, status) = demoChanges[nextDemoChange]
                timer.receive(status, at: time)
                nextDemoChange += 1
            }
            timer.tick(at: elapsed)
            if nextDemoChange == demoChanges.count { isDemoRunning = false }
        } else if !isPractice && timer.phase == .running {
            timer.tick(at: clock())
        }
    }

    var canReadStoredBrushing: Bool {
        canOperateOnStoppedBrush && detailsOperation == nil
    }

    private var canOperateOnStoppedBrush: Bool {
        !isReadingStored && connection.state == .ready && !isPractice &&
            timer.phase != .running && timer.phase != .paused
    }

    var canReadBrushDetails: Bool { canOperateOnStoppedBrush && detailsOperation == nil }
    var isReadingBrushDetails: Bool { detailsOperation == .reading }
    var isSyncingBrushClock: Bool { detailsOperation == .syncingClock }

    private var normalBrushForParameters: DiscoveredBrush? {
        guard connection.canWriteParameter, let brush = connection.connectedBrush,
              brushDetails?.brushID == brush.id, brushDetails?.versions?.mode == .normal else { return nil }
        return brush
    }

    var canReadBrushCalibration: Bool {
        canReadBrushDetails && BrushAdvertisement.supportsCalibration(normalBrushForParameters?.modelCode)
    }

    var canSyncBrushClock: Bool {
        canReadBrushDetails && BrushAdvertisement.supportsClockSync(normalBrushForParameters?.modelCode)
    }

    func readBrushDetails() async {
        guard canReadBrushDetails, let brush = connection.connectedBrush else { return }
        detailsOperation = .reading
        detailsMessage = nil
        defer { detailsOperation = nil }
        let previousCalibration = brushDetails?.brushID == brush.id ? brushDetails?.calibration : nil
        brushDetails = BrushDetails(brushID: brush.id, modelName: BrushAdvertisement.modelName(for: brush.modelCode))
        do {
            let versions = try await connection.readDeviceVersions()
            guard connection.connectedBrush?.id == brush.id else { return }
            brushDetails?.versions = versions
            guard versions.mode == .normal else {
                detailsMessage = "The brush reports bootloader mode."
                return
            }
            brushDetails?.calibration = previousCalibration
            guard let modelCode = brush.modelCode, BrushBattery.supportsModel(modelCode),
                  connection.canWriteParameter else {
                detailsMessage = "Battery information is unavailable for this connection."
                return
            }
            guard canOperateOnStoppedBrush else {
                detailsMessage = "Refresh details after the brush stops."
                return
            }
            let query = Data([0x22])
            let reply = try await connection.exchangeParameter(query, expecting: query)
            guard connection.connectedBrush?.id == brush.id else { return }
            brushDetails?.battery = try BrushBattery(reply: reply, modelCode: modelCode)
        } catch {
            if !Task.isCancelled { detailsMessage = error.localizedDescription }
        }
    }

    func readBrushCalibration() async {
        guard canReadBrushCalibration, let brush = normalBrushForParameters else { return }
        detailsOperation = .reading
        detailsMessage = nil
        defer { detailsOperation = nil }
        do {
            let query = Data([0x43])
            let sensitivity = try await connection.exchangeParameter(query, expecting: query)
            var vectors: [Data] = []
            for selector in UInt8(0)...3 {
                guard connection.connectedBrush?.id == brush.id else { return }
                guard canOperateOnStoppedBrush else {
                    detailsMessage = "Read calibration after the brush stops."
                    return
                }
                let request = Data([0x42, selector])
                let reply = try await connection.exchangeParameter(request, expecting: request)
                vectors.append(reply)
            }
            guard connection.connectedBrush?.id == brush.id else { return }
            brushDetails?.calibration = try BrushCalibration(sensitivityReply: sensitivity, vectorReplies: vectors)
        } catch {
            if !Task.isCancelled { detailsMessage = error.localizedDescription }
        }
    }

    func syncBrushClock() async {
        guard canSyncBrushClock, let brush = normalBrushForParameters else { return }
        let sentAt = wallTime()
        let packet: Data
        do {
            packet = try BrushClock.packet(for: sentAt)
        } catch {
            detailsMessage = error.localizedDescription
            return
        }
        detailsOperation = .syncingClock
        detailsMessage = nil
        defer { detailsOperation = nil }
        do {
            _ = try await connection.exchangeParameter(packet, expecting: Data([0x33]))
            guard connection.connectedBrush?.id == brush.id else { return }
            let displayed = sentAt.formatted(date: .abbreviated, time: .standard)
            detailsMessage = "The brush acknowledged the clock request for \(displayed)."
        } catch {
            if !Task.isCancelled {
                detailsMessage = "Clock confirmation unavailable. The brush may have accepted the time. \(error.localizedDescription)"
            }
        }
    }

    func saveStoredBrushing() async {
        guard canReadStoredBrushing, let brush = connection.connectedBrush else { return }
        isReadingStored = true
        motorInterruptedFileRead = false
        storedMessage = nil
        defer { isReadingStored = false }

        do {
            let result = try await readFirstStoredBrushing(from: connection) { frame, pending in
                let (record, added) = try storedArchive.save(frame, brush: brush, pendingCount: pending, at: wallTime())
                if added { storedHistory.insert(record, at: 0) }
                return added
            }
            let cleanup = result.cleanupWarning == nil ? "" : " The transfer did not close cleanly."
            if let added = result.savedNew {
                let outcome = added ? "Saved the selected recording." : "That recording is already saved."
                let count = result.pendingCount
                let reported = "The brush reported \(count) stored \(count == 1 ? "brushing" : "brushings")."
                storedMessage = "\(outcome) \(reported)\(cleanup)"
            } else {
                storedMessage = "The brush reports no stored brushings.\(cleanup)"
            }
        } catch {
            storedMessage = motorInterruptedFileRead ? "The brush started running during the recording transfer."
                : error.localizedDescription
        }
    }

    func addFamilyPerson(_ name: String) -> Bool {
        changeFamily { _ = try $0.addPerson(named: name) }
    }

    var canExportHistory: Bool {
        !history.isEmpty || !storedHistory.isEmpty || !family.people.isEmpty ||
            historyError != nil || storedArchiveError != nil || !canSaveFamily
    }

    func exportHistory() throws -> Data {
        var warnings = [historyError, storedArchiveError].compactMap { $0 }
        if !canSaveFamily { warnings.append("Family assignments couldn't be opened on this phone.") }
        return try PortableHistory.encode(people: family.people, brushAssignments: family.brushAssignments,
                                          observations: history, recordings: storedHistory,
                                          storedAssignments: family.storedAssignments, warnings: warnings)
    }

    func renameFamilyPerson(_ id: UUID, to name: String) -> Bool {
        changeFamily { try $0.renamePerson(id, to: name) }
    }

    func assignBrush(_ brushID: UUID, to person: UUID?) {
        _ = changeFamily { try $0.assignBrush(brushID, to: person) }
    }

    func assignStored(_ receiptID: String, to person: UUID?) {
        guard storedHistory.contains(where: { $0.id == receiptID }) else { return }
        _ = changeFamily { try $0.assignStored(receiptID, to: person) }
    }

    func assignObserved(_ recordID: UUID, to person: UUID?) {
        guard canSaveFamily, let index = history.firstIndex(where: { $0.id == recordID }) else { return }
        if let person, !family.people.contains(where: { $0.id == person }) {
            familyError = "This person is no longer in the family list."
            return
        }
        guard history[index].personID != person else { return }
        var updated = history
        updated[index].personID = person
        if saveHistory(updated) {
            history = updated
            familyError = nil
        }
    }

    private func changeFamily(_ change: (inout FamilyProfiles) throws -> Void) -> Bool {
        guard canSaveFamily else { return false }
        var updated = family
        do {
            try change(&updated)
            if updated != family {
                try familyStore.save(updated)
                family = updated
            }
            familyError = nil
            return true
        } catch {
            familyError = error.localizedDescription
            return false
        }
    }

    private func loadFamily() {
        do {
            family = try familyStore.load()
        } catch {
            canSaveFamily = false
            familyError = "Family settings couldn't be opened on this phone."
        }
    }

    private func resetTiming() {
        isDemoRunning = false
        isPractice = false
        timer = CoachTimer()
        start = nil
        brushAtStart = nil
        personAtStart = nil
    }

    private func loadStoredArchive() {
        do {
            let archive = try storedArchive.load()
            storedHistory = archive.records
            if archive.unreadableCount > 0 {
                storedArchiveError = "Some saved brush recordings could not be verified."
            }
        } catch {
            storedArchiveError = "The saved brush recordings could not be opened."
        }
    }

    private func endObservation() {
        guard !isPractice else { return }
        timer.disconnect(at: clock())
        start = nil
        brushAtStart = nil
        personAtStart = nil
    }

    private func loadHistory() {
        do {
            let data = try Data(contentsOf: historyURL)
            history = try JSONDecoder().decode([BrushingRecord].self, from: data)
        } catch let error as CocoaError where error.code == .fileReadNoSuchFile {
            return
        } catch {
            canSaveHistory = false
            historyError = "Saved history couldn't be opened on this phone."
        }
    }

    private func saveHistory(_ records: [BrushingRecord]) -> Bool {
        guard canSaveHistory else { return false }
        do {
            let folder = historyURL.deletingLastPathComponent()
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            try JSONEncoder().encode(records).write(to: historyURL, options: .atomic)
            historyError = nil
            return true
        } catch {
            historyError = "This brushing couldn't be saved on this phone."
            return false
        }
    }
}
