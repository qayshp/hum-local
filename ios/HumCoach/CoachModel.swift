import Foundation
import Observation

struct BrushingRecord: Codable, Equatable, Identifiable, Sendable {
    let id: UUID
    let brushID: UUID
    let brushName: String
    let observedStart: Date
    let motorSeconds: TimeInterval
    var personID: UUID?
}

struct HistoryRestoreResult {
    let peopleAdded: Int
    let observationsAdded: Int
    let recordingsAdded: Int
    let checkupsAdded: Int
}

enum StoredReadOperation {
    case single, queue, stoppingQueue
}

enum MotionTrialPhase {
    case starting, recording, stopping
}

private struct HistoryFileIssue: LocalizedError {
    let errorDescription: String?
    init(_ message: String) { errorDescription = message }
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
    private(set) var storedReadOperation: StoredReadOperation?
    private(set) var isImportingStoredCheckup = false
    private(set) var isPractice = false
    private(set) var isDemoRunning = false
    private(set) var isRestoringHistory = false
    private(set) var historyNotices: [String] = []
    private(set) var motionTrialPhase: MotionTrialPhase?
    private(set) var isGuidedMotionTrial = false
    private(set) var isEstimatingSurfaces = false
    private(set) var surfaceFeedback = GuidedSurfaceFeedback.collecting
    private(set) var angleFeedback: AngleFeedback?
    private(set) var motionTrialMessage: String?
    private(set) var motionSampleCount = 0
    private(set) var latestMotionCapture: Data?

    private let historyStorage: HistoryStorage
    private let motionCaptureURL: URL
    let surfaceModelStore: SurfaceModelStore
    private var historyFiles: HistoryFiles?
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
    @ObservationIgnored private var motionTrialID: UUID?
    @ObservationIgnored private var motionCapture: MotionCapture?
    @ObservationIgnored private var surfaceTrial: GuidedSurfaceEstimateTrial?
    @ObservationIgnored private var angleTrial: GuidedAngleTrial?
    @ObservationIgnored private var motionStart: TimeInterval = 0
    @ObservationIgnored private var motionDeadline: Task<Void, Never>?
    @ObservationIgnored private var guidedMotionStopRequested = false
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
        self.historyStorage = HistoryStorage(legacyHistoryURL: location)
        self.motionCaptureURL = location.deletingLastPathComponent().appending(path: "latest-motion-capture.json")
        self.surfaceModelStore = SurfaceModelStore(directory: location.deletingLastPathComponent()
            .appending(path: "surface-models", directoryHint: .isDirectory))
        self.clock = clock
        self.wallTime = wallTime
        self.latestMotionCapture = try? Data(contentsOf: motionCaptureURL)
        do {
            let files = try historyStorage.active()
            historyFiles = files
            loadHistory(from: files.historyURL)
            loadStoredArchive(from: files.storedArchive)
            loadFamily(from: files.familyStore)
            do {
                historyNotices = try files.loadNotices()
            } catch {
                historyNotices = ["The saved notices for this history couldn't be opened."]
            }
        } catch {
            canSaveHistory = false
            canSaveFamily = false
            historyError = error.localizedDescription
        }
        connection.onPacket = { [weak self] data in
            guard let self, self.connection.state == .ready, let brush = self.connection.connectedBrush else { return }
            self.receive(data, from: brush)
        }
        connection.onDisconnect = { [weak self] in
            guard let self else { return }
            self.endObservation()
            self.brushDetails = nil
            self.detailsMessage = nil
            if let id = self.motionTrialID {
                self.finishMotionTrial(id, stopConfirmed: false, message: "Brush disconnected during the motion trial.")
            }
        }
    }

    func scan() {
        guard !isReadingStored, detailsOperation == nil, !isRestoringHistory, motionTrialPhase == nil else { return }
        storedMessage = nil
        resetTiming()
        connection.scan()
    }

    func connect(_ id: UUID) {
        guard !isReadingStored, detailsOperation == nil, !isRestoringHistory, motionTrialPhase == nil else { return }
        storedMessage = nil
        resetTiming()
        connection.connect(id)
    }

    func disconnect() {
        endObservation()
        connection.disconnect()
    }

    func receive(_ data: Data, from brush: DiscoveredBrush) {
        guard !isPractice, !isRestoringHistory, let status = MotorStatus.decode(data) else { return }
        if motionCapture != nil {
            motionCapture?.recordMotor(data, elapsedMS: motionElapsedMS)
            if motionCapture?.isFull == true { stopMotionTrial() }
        }
        if isReadingStored {
            if (status.sessionActive || status.motorOn) && !motorInterruptedFileRead {
                motorInterruptedFileRead = true
                connection.disconnect()
            }
            return
        }
        let previous = timer.phase
        timer.receive(status, at: clock())
        if surfaceTrial != nil || angleTrial != nil {
            surfaceTrial?.updateMotor(active: status.sessionActive && status.motorOn)
            angleTrial?.updateMotor(active: status.sessionActive && status.motorOn)
            refreshSurfaceFeedback()
        }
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
        if ((timer.phase == .running || timer.phase == .paused) && timer.reachedGoal)
            || (timer.phase == .ended && (previous == .running || previous == .paused)) {
            requestGuidedMotionStop()
        }
    }

    func startDemo() {
        guard !isReadingStored, detailsOperation == nil, !isRestoringHistory, motionTrialPhase == nil else { return }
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
            refreshSurfaceFeedback()
            if timer.reachedGoal { requestGuidedMotionStop() }
        }
    }

    var canReadStoredBrushing: Bool {
        !isImportingStoredCheckup && canOperateOnStoppedBrush && detailsOperation == nil && historyFiles != nil
    }

    var isReadingStored: Bool { storedReadOperation != nil }

    private var canOperateOnStoppedBrush: Bool {
        !isReadingStored && !isRestoringHistory && motionTrialPhase == nil && connection.state == .ready && !isPractice &&
            timer.phase != .running && timer.phase != .paused
    }

    var canStartMotionTrial: Bool {
        canOperateOnStoppedBrush && detailsOperation == nil && !isImportingStoredCheckup &&
            connection.connectedBrush?.modelCode == BrushAdvertisement.he1ModelCode && connection.canWriteParameter
    }

    func startMotionTrial(leftHanded: Bool, guidedSurfaces: Bool = false, checkAngles: Bool = false,
                          surfaceModel: SurfaceEstimateModel? = nil, calibratedBrushID: UUID? = nil) async {
        guard canStartMotionTrial, let brush = connection.connectedBrush else { return }
        guard !checkAngles || (guidedSurfaces && surfaceModel == nil) else { return }
        if let surfaceModel {
            guard guidedSurfaces, calibratedBrushID == brush.id,
                  surfaceModel.hand == (leftHanded ? "left" : "right") else { return }
        }
        let id = UUID()
        motionTrialID = id
        motionTrialPhase = .starting
        isGuidedMotionTrial = guidedSurfaces
        isEstimatingSurfaces = surfaceModel != nil
        surfaceFeedback = .collecting
        guidedMotionStopRequested = false
        motionTrialMessage = nil
        motionSampleCount = 0
        do {
            let versions = try await connection.readDeviceVersions()
            guard motionTrialID == id else { return }
            guard versions.mode == .normal, readyStoppedMotionBrush(brush) else {
                finishMotionTrial(id, stopConfirmed: false, message: "Connect a stopped Hum Electric in normal mode.")
                return
            }
            let scaleQuery = Data([0x43])
            let scales = try await connection.exchangeParameter(scaleQuery, expecting: scaleQuery)
            guard motionTrialID == id else { return }
            guard readyStoppedMotionBrush(brush) else {
                finishMotionTrial(id, stopConfirmed: false, message: "Stop brushing before starting a motion trial.")
                return
            }
            let capture = try MotionCapture(startedAt: wallTime(), leftHanded: leftHanded, sensitivityReply: scales,
                                            guidedSurfaces: guidedSurfaces, surfaceModel: surfaceModel)
            motionCapture = capture
            if let surfaceModel {
                let factors = capture.estimationScales
                surfaceTrial = GuidedSurfaceEstimateTrial(model: surfaceModel, accelerometerScale: factors.accelerometer,
                                                        gyroscopeScale: factors.gyroscope)
            } else if checkAngles {
                let factors = capture.estimationScales
                angleTrial = GuidedAngleTrial(accelerometerScale: factors.accelerometer, gyroscopeScale: factors.gyroscope)
                angleFeedback = .waiting
            }
            motionStart = clock()
            try await connection.startMotionCapture(leftHanded: leftHanded) { [weak self] data in
                self?.receiveMotionTrialSample(data, id: id)
            }
            guard motionTrialID == id else { return }
            motionTrialPhase = .recording
            if motionCapture?.isFull == true || guidedMotionStopRequested {
                stopMotionTrial()
                return
            }
            motionDeadline = Task { [weak self] in
                do { try await Task.sleep(for: .seconds(180)) } catch { return }
                guard self?.motionTrialID == id else { return }
                self?.stopMotionTrial()
            }
        } catch {
            finishMotionTrial(id, stopConfirmed: false, message: error.localizedDescription)
        }
    }

    private func readyStoppedMotionBrush(_ brush: DiscoveredBrush) -> Bool {
        connection.state == .ready && connection.connectedBrush?.id == brush.id &&
            timer.phase != .running && timer.phase != .paused
    }

    private var motionElapsedMS: Int { Int(max(0, (clock() - motionStart) * 1_000)) }

    private var estimationPrompt: String? {
        timer.phase == .running && !guidedMotionStopRequested ? timer.surfacePrompt?.zone : nil
    }

    private func refreshSurfaceFeedback() {
        guard surfaceTrial != nil || angleTrial != nil else { return }
        surfaceTrial?.advance(to: motionElapsedMS, prompt: estimationPrompt)
        angleTrial?.advance(to: motionElapsedMS, prompt: estimationPrompt)
        publishSurfaceFeedback()
    }

    private func publishSurfaceFeedback() {
        if let display = surfaceTrial?.feedback, surfaceFeedback != display { surfaceFeedback = display }
        if angleFeedback != angleTrial?.feedback { angleFeedback = angleTrial?.feedback }
    }

    private func receiveMotionTrialSample(_ data: Data, id: UUID) {
        guard motionTrialID == id else { return }
        let target = isGuidedMotionTrial && !guidedMotionStopRequested ? timer.surfacePrompt?.zone : nil
        let elapsedMS = motionElapsedMS
        let index = motionCapture?.recordMotion(data, elapsedMS: elapsedMS, targetZone: target)
        if motionTrialPhase == .recording, surfaceTrial != nil || angleTrial != nil {
            if let index {
                angleTrial?.feed(data, at: elapsedMS, prompt: estimationPrompt)
                if let estimate = surfaceTrial?.feed(data, at: elapsedMS, prompt: estimationPrompt) {
                    motionCapture?.recordSurfaceEstimate(estimate, endingAt: index)
                }
            } else {
                surfaceTrial?.resetWindow()
                angleTrial?.resetWindow()
            }
            publishSurfaceFeedback()
        }
        if let count = motionCapture?.sampleCount, count != motionSampleCount, count == 1 || count.isMultiple(of: 25) {
            motionSampleCount = count
        }
        if motionCapture?.isFull == true { stopMotionTrial() }
    }

    private func requestGuidedMotionStop() {
        guard isGuidedMotionTrial, !guidedMotionStopRequested, motionCapture != nil else { return }
        // The motor may finish between enabling the stream and acknowledging it.
        guidedMotionStopRequested = true
        if motionTrialPhase == .recording { stopMotionTrial() }
    }

    func stopMotionTrial() {
        guard let id = motionTrialID else { return }
        switch motionTrialPhase {
        case .starting:
            connection.disconnect()
        case .recording:
            motionTrialPhase = .stopping
            surfaceTrial = nil
            angleTrial = nil
            angleFeedback = nil
            surfaceFeedback = .collecting
            motionDeadline?.cancel()
            Task {
                guard motionTrialID == id else { return }
                do {
                    try await connection.stopMotionCapture()
                    finishMotionTrial(id, stopConfirmed: true, message: "Motion trial saved.")
                } catch {
                    finishMotionTrial(id, stopConfirmed: false, message: error.localizedDescription)
                }
            }
        case .stopping, nil:
            break
        }
    }

    private func finishMotionTrial(_ id: UUID, stopConfirmed: Bool, message: String) {
        guard motionTrialID == id else { return }
        let captured = motionCapture
        motionDeadline?.cancel()
        motionDeadline = nil
        motionTrialID = nil
        motionCapture = nil
        motionTrialPhase = nil
        isGuidedMotionTrial = false
        isEstimatingSurfaces = false
        surfaceTrial = nil
        angleTrial = nil
        angleFeedback = nil
        surfaceFeedback = .collecting
        guidedMotionStopRequested = false
        motionSampleCount = captured?.sampleCount ?? 0
        motionTrialMessage = message
        guard let captured, captured.sampleCount > 0 else {
            if stopConfirmed { motionTrialMessage = "No motion samples were received." }
            return
        }
        do {
            let data = try captured.encoded(stopConfirmed: stopConfirmed)
            latestMotionCapture = data
            try FileManager.default.createDirectory(at: motionCaptureURL.deletingLastPathComponent(),
                                                    withIntermediateDirectories: true)
            try data.write(to: motionCaptureURL, options: .atomic)
            if !stopConfirmed { motionTrialMessage = "\(message) Partial motion saved." }
        } catch {
            motionTrialMessage = "Could not save the motion trial. \(error.localizedDescription)"
        }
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
        await saveStoredBrushings(queued: false)
    }

    func saveQueuedBrushings() async {
        await saveStoredBrushings(queued: true)
    }

    func stopQueuedBrushings() {
        if storedReadOperation == .queue { storedReadOperation = .stoppingQueue }
    }

    private func saveStoredBrushings(queued: Bool) async {
        guard canReadStoredBrushing, let brush = connection.connectedBrush,
              let storedArchive = historyFiles?.storedArchive else { return }
        storedReadOperation = queued ? .queue : .single
        motorInterruptedFileRead = false
        storedMessage = nil
        defer { storedReadOperation = nil }

        var verified = 0
        let save: (Data, Int) throws -> Bool = { frame, pending in
            let (record, added) = try storedArchive.save(frame, brush: brush, pendingCount: pending, at: self.wallTime())
            if added { self.storedHistory.insert(record, at: 0) }
            if queued {
                verified += 1
                self.storedMessage = "Verified \(verified) of \(pending) queued recordings."
            }
            return added
        }

        do {
            if queued {
                let result = try await readStoredBrushingQueue(from: connection,
                    shouldStop: { self.storedReadOperation == .stoppingQueue }, save: save)
                storedMessage = queueMessage(result)
                return
            }
            let result = try await readFirstStoredBrushing(from: connection, save: save)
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

    private func queueMessage(_ result: StoredQueueRead) -> String {
        let outcome: String
        switch result.stopReason {
        case .empty: outcome = "The brush reports no stored brushings."
        case .complete: outcome = "Queued read complete."
        case .repeatedFile: outcome = "Stopped at a repeated recording."
        case .countChanged: outcome = "Stopped after the queue count changed."
        case .stopped: outcome = "Queued read stopped."
        case .interrupted:
            outcome = motorInterruptedFileRead ? "The brush started running during the recording transfer."
                : "Queued read interrupted."
        }
        var parts = [outcome]
        if result.distinctFiles > 0 {
            let verified = formattedRecordings(result.distinctFiles, kind: "distinct")
            let saved = formattedRecordings(result.savedNew, kind: "new")
            parts.append("Verified \(verified). Saved \(saved).")
        }
        if let before = result.pendingBefore, let after = result.pendingAfter, before != 0 {
            parts.append("The brush reported \(before) queued before the read and \(after) afterward.")
        }
        if let warning = result.warning { parts.append(warning) }
        return parts.joined(separator: " ")
    }

    private func formattedRecordings(_ count: Int, kind: String) -> String {
        "\(count) \(kind) \(count == 1 ? "recording" : "recordings")"
    }

    func addFamilyPerson(_ name: String) -> Bool {
        changeFamily { _ = try $0.addPerson(named: name) }
    }

    var canImportStoredCheckup: Bool {
        historyFiles != nil && !isImportingStoredCheckup && !isRestoringHistory && !isReadingStored && motionTrialPhase == nil
    }

    func importStoredCheckup(_ url: URL, for receiptID: String) async throws -> StoredBrushingReceipt {
        guard canImportStoredCheckup, let files = historyFiles,
              storedHistory.contains(where: {
                  $0.id == receiptID && $0.acceptsHE1Checkup && $0.timing?.motorSeconds != nil
              }) else {
            throw HistoryFileIssue("Choose a saved Classic recording after any current history operation finishes.")
        }
        isImportingStoredCheckup = true
        defer { isImportingStoredCheckup = false }
        let checkup = try await Task.detached(priority: .userInitiated) {
            let data = try Self.readPickedFile(url, maximumBytes: StoredCheckup.maximumReportBytes,
                                               prompt: "Choose a Hum Electric check-up JSON file.")
            return try StoredCheckup.decode(data)
        }.value
        try Task.checkCancellation()
        guard !isRestoringHistory, historyFiles?.historyURL == files.historyURL,
              let index = storedHistory.firstIndex(where: { $0.id == receiptID }) else {
            throw HistoryFileIssue("History changed during import. Open the saved recording and try again.")
        }
        let saved = try files.storedArchive.attach(checkup, to: receiptID)
        storedHistory[index] = saved
        return saved
    }

    var canExportHistory: Bool {
        historyFiles != nil && !isRestoringHistory && (!history.isEmpty || !storedHistory.isEmpty || !family.people.isEmpty ||
            historyError != nil || storedArchiveError != nil || !canSaveFamily || !historyNotices.isEmpty)
    }

    func exportHistory() throws -> Data {
        var warnings = historyNotices + [historyError, storedArchiveError].compactMap { $0 }
        if !canSaveFamily { warnings.append("Family assignments couldn't be opened on this phone.") }
        return try PortableHistory.encode(people: family.people, brushAssignments: family.brushAssignments,
                                          observations: history, recordings: storedHistory,
                                          storedAssignments: family.storedAssignments, warnings: warnings)
    }

    var canRestoreHistory: Bool {
        guard historyFiles != nil, !isRestoringHistory, !isImportingStoredCheckup, !isReadingStored, detailsOperation == nil,
              motionTrialPhase == nil,
              !isDemoRunning, timer.phase != .running, timer.phase != .paused else { return false }
        switch connection.state {
        case .idle, .unavailable: return true
        default: return false
        }
    }

    func prepareHistoryRestore(_ url: URL) async throws -> PortableHistorySnapshot {
        guard canRestoreHistory else { throw HistoryFileIssue("Finish brushing and disconnect before restoring history.") }
        isRestoringHistory = true
        defer { isRestoringHistory = false }
        return try await Task.detached(priority: .userInitiated) {
            let data = try Self.readPickedFile(url, maximumBytes: PortableHistory.maximumBytes,
                                               prompt: "Choose a Hum Coach JSON backup file.")
            return try PortableHistory.decode(data)
        }.value
    }

    private nonisolated static func readPickedFile(_ url: URL, maximumBytes: Int, prompt: String) throws -> Data {
        let scoped = url.startAccessingSecurityScopedResource()
        defer { if scoped { url.stopAccessingSecurityScopedResource() } }
        let values = try url.resourceValues(forKeys: [.isRegularFileKey])
        guard values.isRegularFile == true else { throw HistoryFileIssue(prompt) }
        let file = try FileHandle(forReadingFrom: url)
        defer { try? file.close() }
        return try file.read(upToCount: maximumBytes + 1) ?? Data()
    }

    func restoreHistory(_ snapshot: PortableHistorySnapshot) async throws -> HistoryRestoreResult {
        guard canRestoreHistory, let expected = historyFiles else {
            throw HistoryFileIssue("Finish brushing and disconnect before restoring history.")
        }
        isRestoringHistory = true
        defer { isRestoringHistory = false }
        let storage = historyStorage
        var notices = historyNotices
        if !canSaveHistory, let historyError { notices.append(historyError) }
        if let storedArchiveError { notices.append(storedArchiveError) }
        if !canSaveFamily { notices.append("Family assignments couldn't be opened on this phone.") }
        let current = PortableHistorySnapshot(family: family, observations: history,
                                              recordings: storedHistory, warnings: notices)
        let repairingStorage = !canSaveHistory || !canSaveFamily || storedArchiveError != nil || historyError != nil
        let (merged, installed) = try await Task.detached(priority: .userInitiated) {
            () throws -> (PortableHistorySnapshot, HistoryFiles?) in
            let merged = try PortableHistory.merge(snapshot, into: current)
            if merged == current, !repairingStorage { return (merged, nil) }
            return (merged, try storage.install(merged, replacing: expected))
        }.value
        if let installed {
            historyFiles = installed
            history = merged.observations
            storedHistory = merged.recordings
            family = merged.family
            historyNotices = merged.warnings
            historyError = nil
            storedArchiveError = nil
            familyError = nil
            canSaveHistory = true
            canSaveFamily = true
        }
        return HistoryRestoreResult(peopleAdded: merged.family.people.count - current.family.people.count,
                                    observationsAdded: merged.observations.count - current.observations.count,
                                    recordingsAdded: merged.recordings.count - current.recordings.count,
                                    checkupsAdded: merged.recordings.filter { $0.checkup != nil }.count
                                        - current.recordings.filter { $0.checkup != nil }.count)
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
        guard canSaveFamily, !isRestoringHistory,
              let index = history.firstIndex(where: { $0.id == recordID }) else { return }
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
        guard canSaveFamily, !isRestoringHistory, let familyStore = historyFiles?.familyStore else { return false }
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

    private func loadFamily(from familyStore: FamilyProfileStore) {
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

    private func loadStoredArchive(from storedArchive: StoredBrushingArchive) {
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
        refreshSurfaceFeedback()
        start = nil
        brushAtStart = nil
        personAtStart = nil
    }

    private func loadHistory(from historyURL: URL) {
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
        guard canSaveHistory, !isRestoringHistory, let historyURL = historyFiles?.historyURL else { return false }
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
