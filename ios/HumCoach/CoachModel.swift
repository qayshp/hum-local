import Foundation
import Observation

struct BrushingRecord: Codable, Equatable, Identifiable {
    let id: UUID
    let brushID: UUID
    let brushName: String
    let observedStart: Date
    let motorSeconds: TimeInterval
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
    private(set) var storedMessage: String?
    private(set) var isReadingStored = false
    private(set) var isPractice = false
    private(set) var isDemoRunning = false

    private let historyURL: URL
    private let storedArchive: StoredBrushingArchive
    private let clock: () -> TimeInterval
    private let wallTime: () -> Date
    private var start: Date?
    private var brushAtStart: DiscoveredBrush?
    private var canSaveHistory = true
    private var motorInterruptedFileRead = false
    private var demoOrigin: TimeInterval = 0
    private var nextDemoChange = 0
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
        self.storedArchive = StoredBrushingArchive(directory: location.deletingLastPathComponent()
            .appending(path: "stored-brushings", directoryHint: .isDirectory))
        self.clock = clock
        self.wallTime = wallTime
        loadHistory()
        loadStoredArchive()
        connection.onPacket = { [weak self] data in
            guard let self, self.connection.state == .ready, let brush = self.connection.connectedBrush else { return }
            self.receive(data, from: brush)
        }
        connection.onDisconnect = { [weak self] in self?.endObservation() }
    }

    func scan() {
        guard !isReadingStored else { return }
        storedMessage = nil
        resetTiming()
        connection.scan()
    }

    func connect(_ id: UUID) {
        guard !isReadingStored else { return }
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
        }
        if timer.phase == .ended && previous != .ended {
            if let start, let brushAtStart, brushAtStart.id == brush.id, timer.elapsed > 0 {
                let record = BrushingRecord(id: UUID(), brushID: brush.id, brushName: brush.name,
                                            observedStart: start, motorSeconds: timer.elapsed)
                history.insert(record, at: 0)
                saveHistory()
            }
            start = nil
            brushAtStart = nil
        }
    }

    func startDemo() {
        guard !isReadingStored else { return }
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
        !isReadingStored && connection.state == .ready &&
            timer.phase != .running && timer.phase != .paused && !isPractice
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

    private func resetTiming() {
        isDemoRunning = false
        isPractice = false
        timer = CoachTimer()
        start = nil
        brushAtStart = nil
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

    private func saveHistory() {
        guard canSaveHistory else { return }
        do {
            let folder = historyURL.deletingLastPathComponent()
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            try JSONEncoder().encode(history).write(to: historyURL, options: .atomic)
            historyError = nil
        } catch {
            historyError = "This brushing couldn't be saved on this phone."
        }
    }
}
