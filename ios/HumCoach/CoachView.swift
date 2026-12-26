import Foundation
import SwiftUI
import UniformTypeIdentifiers

private enum CoachStyle: String {
    case timer, garden, surfaces
}

@MainActor
struct CoachView: View {
    @Environment(\.scenePhase) private var scenePhase
    @Environment(\.accessibilityVoiceOverEnabled) private var voiceOverEnabled
    @AppStorage("hum-coach-style") private var style = CoachStyle.timer
    @State private var model = CoachModel()
    @State private var voice = CoachVoice()
    @State private var speaksCues = false
    @State private var showsHistory = false

    private let mint = Color(red: 0.08, green: 0.43, blue: 0.34)
    private var needsTicks: Bool { model.isDemoRunning || model.timer.phase == .running }
    private var speechState: CoachSpeechState {
        CoachSpeechState(phase: model.timer.phase, area: model.timer.area,
                         reachedGoal: model.timer.reachedGoal,
                         enabled: speaksCues && scenePhase == .active && !voiceOverEnabled,
                         surface: style == .surfaces ? model.timer.surfacePrompt : nil)
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 22) {
                    coachControls
                    timerCard
                    switch style {
                    case .garden:
                        CoachGardenView(timer: model.timer)
                    case .timer:
                        areaGrid
                    case .surfaces:
                        SurfaceReplayControls(model: model)
                    }
                    connectionPanel
                }
                .padding(20)
                .frame(maxWidth: 540)
                .frame(maxWidth: .infinity)
            }
            .background(Color(uiColor: .systemGroupedBackground))
            .navigationTitle("Hum Local")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    NavigationLink {
                        FamilyView(model: model)
                    } label: {
                        Label("Family", systemImage: "person.2")
                    }
                    .disabled(model.isGuidedMotionTrial)
                    .accessibilityIdentifier("family-button")
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button("History", systemImage: "clock.arrow.circlepath") { showsHistory = true }
                        .disabled(model.isGuidedMotionTrial)
                        .accessibilityIdentifier("history-button")
                }
            }
            .sheet(isPresented: $showsHistory) { HistorySheet(model: model) }
        }
        .tint(mint)
        .task(id: needsTicks) {
            guard needsTicks else { return }
            // The timer takes elapsed time from a monotonic clock, independent of UI refresh frequency.
            while !Task.isCancelled {
                model.tick()
                do { try await Task.sleep(for: .milliseconds(100)) }
                catch { return }
            }
        }
        .onChange(of: scenePhase) { _, phase in
            if phase == .background { model.pauseForBackground() }
        }
        .onChange(of: speechState, initial: true) { _, state in voice.update(state) }
        .onDisappear {
            voice.stop()
            if model.isGuidedMotionTrial { model.stopMotionTrial() }
        }
    }

    private var coachControls: some View {
        VStack(spacing: 11) {
            Picker("Coach style", selection: $style) {
                Text("Timer").tag(CoachStyle.timer)
                Text("Garden").tag(CoachStyle.garden)
                Text("Surfaces").tag(CoachStyle.surfaces)
            }
            .pickerStyle(.segmented)
            .disabled(model.isGuidedMotionTrial)
            .accessibilityIdentifier("coach-style-picker")
            Toggle(isOn: $speaksCues) {
                Label("Spoken cues", systemImage: "speaker.wave.2")
                    .font(.subheadline.weight(.medium))
            }
            .accessibilityIdentifier("coach-spoken-cues")
        }
    }

    private var instruction: String {
        switch model.timer.phase {
        case .idle:
            if model.connection.state == .ready {
                return "Ready. Start your brush."
            }
            return style == .surfaces ? "Two-minute surface coach" : "Two-minute timer"
        case .paused: return "Paused"
        case .running:
            if model.timer.reachedGoal { return "Two minutes complete" }
            if style == .surfaces, let surface = model.timer.surfacePrompt { return surface.label }
            if let area = model.timer.area { return "Brush your \(area.label.lowercased())" }
            return "Brushing"
        case .ended:
            if model.isPractice { return "Demo complete" }
            return model.timer.reachedGoal ? "Two minutes complete" : "Brushing finished"
        case .interrupted:
            return model.isPractice ? "Demo stopped" : "Brushing interrupted"
        }
    }

    private var timerCard: some View {
        VStack(spacing: 12) {
            Text(instruction)
                .font(.title3.weight(.semibold))
                .accessibilityIdentifier("coach-instruction")
            if style == .surfaces, let surface = model.timer.surfacePrompt,
               let index = SurfacePrompt.sequence.firstIndex(of: surface) {
                if model.timer.phase == .paused { Text(surface.label).font(.subheadline) }
                Text("Surface \(index + 1) of \(SurfacePrompt.sequence.count)")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    .accessibilityIdentifier("coach-surface-progress")
            }
            Text(clockText(model.timer.elapsed))
                .font(.system(.largeTitle, design: .rounded, weight: .bold))
                .monospacedDigit()
                .contentTransition(.numericText())
                .accessibilityLabel("Observed motor time")
                .accessibilityValue(clockText(model.timer.elapsed))
                .accessibilityIdentifier("coach-clock")
            ProgressView(value: min(model.timer.elapsed, CoachTimer.goalSeconds), total: CoachTimer.goalSeconds)
                .accessibilityLabel("Two-minute goal")
            if style == .surfaces, model.motionTrialPhase == .recording, model.timer.phase == .running,
               let feedback = model.angleFeedback {
                angleCue(feedback)
            }
            Text(model.isPractice ? "Simulated practice" : style == .surfaces ? "Timed surface cues" : "Timed area cues")
                .font(.footnote)
                .foregroundStyle(.secondary)
        }
        .multilineTextAlignment(.center)
        .padding(22)
        .frame(maxWidth: .infinity)
        .background(.background, in: RoundedRectangle(cornerRadius: 24))
    }

    private func angleCue(_ feedback: AngleFeedback) -> some View {
        Group {
            switch feedback {
            case .waiting: Label("Collecting motion…", systemImage: "waveform")
            case .still: Label("Try a brushing motion", systemImage: "arrow.left.and.right")
            case .uncertain: Label("Angle uncertain", systemImage: "questionmark.circle")
            case .fits: Label("Angle fits prompt", systemImage: "checkmark.circle")
            case .check: Label("Check angle", systemImage: "angle")
            }
        }
        .font(.headline)
        .accessibilityIdentifier("guided-angle-feedback")
    }

    private var areaGrid: some View {
        LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())], spacing: 10) {
            ForEach([MouthArea.upperLeft, .upperRight, .lowerLeft, .lowerRight]) { area in
                let active = model.timer.area == area
                Text(area.label)
                    .font(.callout.weight(active ? .bold : .medium))
                    .foregroundStyle(active ? Color.white : Color.primary)
                    .frame(maxWidth: .infinity, minHeight: 52)
                    .padding(.horizontal, 6)
                    .background(active ? mint : Color(uiColor: .secondarySystemGroupedBackground),
                                in: RoundedRectangle(cornerRadius: 14))
                    .accessibilityAddTraits(active ? .isSelected : [])
            }
        }
    }

    @ViewBuilder
    private var connectionPanel: some View {
        if model.isGuidedMotionTrial {
            EmptyView()
        } else if model.isDemoRunning {
            Button("Stop demo", action: model.stopDemo)
                .buttonStyle(.bordered)
        } else if model.isReadingStored {
            VStack(spacing: 12) {
                StoredReadControls(model: model)
                    .buttonStyle(.bordered)
            }
        } else {
            VStack(alignment: .leading, spacing: 12) {
                switch model.connection.state {
                case .ready:
                    if let brush = model.connection.connectedBrush {
                        Text(brushLabel(brush)).font(.headline)
                        NavigationLink {
                            BrushDetailsView(model: model, brush: brush)
                        } label: {
                            Label("Brush details", systemImage: "info.circle")
                        }
                        .accessibilityIdentifier("brush-details-link")
                    }
                    Button("Disconnect", action: model.disconnect).buttonStyle(.bordered)
                case .connecting:
                    ProgressView("Connecting to the brush…")
                    Button("Cancel", action: model.disconnect).buttonStyle(.bordered)
                case .scanning:
                    ProgressView("Looking for nearby brushes…")
                    discoveredBrushes
                    Button("Stop search", action: model.disconnect).buttonStyle(.bordered)
                case .idle, .unavailable:
                    if case let .unavailable(message) = model.connection.state {
                        Text(message).foregroundStyle(.secondary)
                    }
                    discoveredBrushes
                    Button("Find nearby brushes", action: model.scan)
                        .buttonStyle(.borderedProminent)
                        .accessibilityIdentifier("find-brushes")
                    Button("Try demo", action: model.startDemo)
                        .buttonStyle(.bordered)
                        .accessibilityIdentifier("try-demo")
                }
                if let error = model.historyError {
                    Text(error).font(.footnote).foregroundStyle(.secondary)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(16)
            .background(.background, in: RoundedRectangle(cornerRadius: 18))
        }
    }

    private var discoveredBrushes: some View {
        ForEach(model.connection.brushes) { brush in
            Button {
                model.connect(brush.id)
            } label: {
                LabeledContent(brushLabel(brush), value: "Connect")
                    .contentShape(Rectangle())
            }
            .buttonStyle(.bordered)
        }
    }

    private func brushLabel(_ brush: DiscoveredBrush) -> String {
        "\(brush.name) · \(brush.id.uuidString.suffix(4))"
    }
}

@MainActor
private struct SurfaceReplayControls: View {
    let model: CoachModel
    @State private var leftHanded = false
    @State private var checkAngles = false
    @State private var exporting = false
    @State private var document: HistoryDocument?
    @State private var exportError: String?
    @State private var loadedBrush: UUID?
    @State private var installedModel: SurfaceEstimateModel?
    @State private var modelError: String?
    @State private var importBrush: UUID?
    @State private var pickingModel = false
    @State private var importingModel = false

    private var connectedHE1: DiscoveredBrush? {
        let brush = model.connection.connectedBrush
        return brush?.modelCode == BrushAdvertisement.he1ModelCode ? brush : nil
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            if model.isGuidedMotionTrial {
                switch model.motionTrialPhase {
                case .starting:
                    ProgressView("Preparing motion recording…")
                    Button("Cancel", role: .cancel, action: model.stopMotionTrial)
                case .recording:
                    if model.isEstimatingSurfaces, model.timer.phase == .running {
                        surfaceFeedback
                    }
                    LabeledContent("Motion recording", value: "\(model.motionSampleCount) samples")
                    Button("Stop recording", systemImage: "stop.circle", action: model.stopMotionTrial)
                        .accessibilityIdentifier("stop-guided-motion")
                case .stopping:
                    ProgressView("Finishing motion recording…")
                case nil:
                    EmptyView()
                }
            } else {
                if let brush = connectedHE1 {
                    Toggle("Left-handed brushing", isOn: $leftHanded)
                        .disabled(!model.canStartMotionTrial)
                    Toggle("Show angle feedback", isOn: $checkAngles)
                        .disabled(!model.canStartMotionTrial)
                        .accessibilityIdentifier("guided-angle-toggle")
                    if checkAngles {
                        Text("During guided recording, compare the handle angle with each prompt. Several surfaces can fit the same angle.")
                            .font(.footnote)
                            .foregroundStyle(.secondary)
                    }
                    Button("Record guided motion", systemImage: "record.circle") {
                        Task {
                            await model.startMotionTrial(leftHanded: leftHanded, guidedSurfaces: true,
                                                         checkAngles: checkAngles)
                        }
                    }
                    .disabled(!model.canStartMotionTrial)
                    .accessibilityIdentifier("start-guided-motion")
                    calibrationControls(for: brush.id)
                }
                if let data = model.latestMotionCapture, model.motionTrialPhase == nil {
                    Button("Export latest motion recording", systemImage: "square.and.arrow.up") {
                        exportError = nil
                        document = HistoryDocument(contents: data)
                        exporting = true
                    }
                    .accessibilityIdentifier("export-guided-motion")
                }
            }
            if let message = model.motionTrialMessage {
                Text(message).foregroundStyle(.secondary)
            }
            if let exportError {
                Text(exportError).foregroundStyle(.secondary)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .buttonStyle(.bordered)
        .task(id: connectedHE1?.id) { await loadSurfaceModel(for: connectedHE1?.id) }
        .fileImporter(isPresented: $pickingModel, allowedContentTypes: [.json]) { result in
            let brush = importBrush
            importBrush = nil
            switch result {
            case .success(let url):
                if let brush { Task { await importSurfaceModel(url, for: brush) } }
            case .failure(let error):
                if (error as? CocoaError)?.code != .userCancelled { modelError = error.localizedDescription }
            }
        }
        .fileExporter(isPresented: $exporting, document: document,
                      contentType: .json, defaultFilename: "hum-motion-capture.json") { result in
            if case let .failure(error) = result { exportError = error.localizedDescription }
        }
    }

    @ViewBuilder
    private func calibrationControls(for brush: UUID) -> some View {
        if loadedBrush == brush {
            Button(installedModel == nil ? "Import surface model for this brush" : "Replace surface model",
                   systemImage: "square.and.arrow.down") {
                importBrush = brush
                pickingModel = true
            }
            .disabled(!model.canStartMotionTrial || importingModel)
            .accessibilityIdentifier("import-surface-model")
            if let installedModel {
                let handMatches = installedModel.hand == (leftHanded ? "left" : "right")
                LabeledContent(installedModel.hand == "left" ? "Left-hand calibration" : "Right-hand calibration") {
                    Text("\(installedModel.classes.count) surfaces")
                }
                .font(.footnote)
                .foregroundStyle(.secondary)
                Button("Record experimental estimate trial", systemImage: "waveform") {
                    Task {
                        await model.startMotionTrial(leftHanded: leftHanded, guidedSurfaces: true,
                                                     surfaceModel: installedModel, calibratedBrushID: brush)
                    }
                }
                .disabled(!model.canStartMotionTrial || !handMatches || importingModel)
                .accessibilityIdentifier("start-surface-estimate-trial")
            }
        }
        if importingModel { ProgressView("Checking surface model…") }
        if let modelError, loadedBrush == brush {
            Text(verbatim: modelError).foregroundStyle(.secondary)
        }
    }

    @ViewBuilder
    private var surfaceFeedback: some View {
        Group {
            switch model.surfaceFeedback {
            case .collecting:
                LabeledContent("Experimental estimate", value: "Collecting motion…")
            case .uncertain:
                LabeledContent("Experimental estimate", value: "Surface uncertain")
            case .estimated(let zone):
                let label = SurfacePrompt.sequence.first { $0.zone == zone }?.label ?? zone
                LabeledContent("Experimental estimate") { Text(verbatim: label) }
            }
        }
        .accessibilityIdentifier("experimental-surface-estimate")
    }

    private func loadSurfaceModel(for brush: UUID?) async {
        loadedBrush = nil
        installedModel = nil
        modelError = nil
        guard let brush else { return }
        let store = model.surfaceModelStore
        do {
            let found = try await Task.detached { try store.load(for: brush) }.value
            guard !Task.isCancelled, connectedHE1?.id == brush else { return }
            installedModel = found
        } catch {
            guard !Task.isCancelled, connectedHE1?.id == brush else { return }
            modelError = error.localizedDescription
        }
        loadedBrush = brush
    }

    private func importSurfaceModel(_ url: URL, for brush: UUID) async {
        guard !importingModel else { return }
        importingModel = true
        modelError = nil
        defer { importingModel = false }
        let store = model.surfaceModelStore
        do {
            let imported = try await Task.detached { try store.importModel(from: url, for: brush) }.value
            if connectedHE1?.id == brush { installedModel = imported }
        } catch {
            if connectedHE1?.id == brush { modelError = error.localizedDescription }
        }
    }
}

@MainActor
private struct StoredReadControls: View {
    let model: CoachModel

    var body: some View {
        switch model.storedReadOperation {
        case .single:
            ProgressView("Reading stored brushing…")
            Button("Cancel", action: model.disconnect)
        case .queue:
            ProgressView("Reading queued brushings…")
            if let message = model.storedMessage { Text(message).foregroundStyle(.secondary) }
            Button("Stop after current recording", action: model.stopQueuedBrushings)
                .accessibilityIdentifier("stop-queued-brushings")
        case .stoppingQueue:
            ProgressView("Finishing the current recording…")
        case nil:
            EmptyView()
        }
    }
}

@MainActor
private struct HistorySheet: View {
    @Environment(\.dismiss) private var dismiss
    @State private var exporting = false
    @State private var exported: HistoryExport?
    @State private var exportError: String?
    @State private var importing = false
    @State private var importTarget = HistoryImportTarget.backup
    @State private var checkupError: String?
    @State private var presentedCheckup: StoredBrushingReceipt?
    @State private var restorePreview: HistoryRestorePreview?
    @State private var restoreError: String?
    @State private var restoreResult: HistoryRestoreResult?
    @State private var filter = HistoryPersonFilter.all
    let model: CoachModel

    var body: some View {
        let observed = model.history.filter { filter.includes(knownPerson($0.personID)) }
        let stored = model.storedHistory.filter { filter.includes(knownPerson(model.family.storedAssignments[$0.id])) }
        NavigationStack {
            List {
                Picker("Show brushings", selection: $filter) {
                    Text("All").tag(HistoryPersonFilter.all)
                    Text("Unassigned").tag(HistoryPersonFilter.unassigned)
                    ForEach(model.family.people) { person in
                        Text(model.family.displayName(for: person.id) ?? person.name)
                            .tag(HistoryPersonFilter.person(person.id))
                    }
                }
                .pickerStyle(.menu)
                .accessibilityIdentifier("history-person-filter")
                if model.isReadingStored || model.connection.state == .ready || model.storedMessage != nil {
                    Section("On the brush") {
                        if model.isReadingStored {
                            StoredReadControls(model: model)
                        } else if model.canReadStoredBrushing {
                            Button("Save a stored brushing") { Task { await model.saveStoredBrushing() } }
                            Button("Save queued brushings") { Task { await model.saveQueuedBrushings() } }
                                .accessibilityIdentifier("save-queued-brushings")
                        } else if model.connection.state == .ready {
                            Text("Stop the brush before saving a stored brushing.").foregroundStyle(.secondary)
                        }
                        if !model.isReadingStored, let message = model.storedMessage {
                            Text(message).foregroundStyle(.secondary)
                        }
                    }
                }
                if observed.isEmpty && stored.isEmpty {
                    Text(emptyMessage)
                        .foregroundStyle(.secondary)
                        .accessibilityIdentifier("history-empty")
                }
                Section {
                    NavigationLink {
                        RecoveredHistoryView()
                    } label: {
                        Label("Recovered Colgate history", systemImage: "tray.full")
                    }
                    .accessibilityIdentifier("recovered-history-link")
                }
                backupSection
                if !model.historyNotices.isEmpty {
                    Section("Backup notices") {
                        ForEach(Array(model.historyNotices.enumerated()), id: \.offset) { _, notice in
                            Text(verbatim: notice)
                        }
                    }
                }
                if !observed.isEmpty {
                    Section("Observed on this iPhone") {
                        ForEach(observed) { record in
                            VStack(alignment: .leading, spacing: 4) {
                                LabeledContent("\(record.brushName) · \(record.brushID.uuidString.suffix(4))",
                                               value: clockText(record.motorSeconds))
                                Text(record.observedStart.formatted(date: .abbreviated, time: .shortened))
                                    .font(.footnote)
                                    .foregroundStyle(.secondary)
                                PersonAssignmentPicker(family: model.family, selection: Binding(
                                    get: { knownPerson(record.personID) },
                                    set: { model.assignObserved(record.id, to: $0) }))
                            }
                        }
                    }
                }
                if !stored.isEmpty {
                    Section("Saved from a brush") {
                        if model.isImportingStoredCheckup {
                            ProgressView("Checking score…")
                        }
                        ForEach(stored) { receipt in
                            storedRow(receipt)
                        }
                    }
                }
                if let error = model.historyError { Text(error).foregroundStyle(.secondary) }
                if let error = model.storedArchiveError { Text(error).foregroundStyle(.secondary) }
                if let error = model.familyError { Text(error).foregroundStyle(.secondary) }
                if let error = exportError { Text(error).foregroundStyle(.secondary) }
            }
            .disabled(model.isRestoringHistory)
            .navigationTitle("History")
            .navigationBarTitleDisplayMode(.inline)
            .navigationDestination(isPresented: Binding(
                get: { restorePreview != nil },
                set: { if !$0 { restorePreview = nil } }
            )) {
                if let preview = restorePreview { restoreReview(preview) }
            }
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    NavigationLink {
                        FamilyView(model: model)
                    } label: {
                        Label("Family", systemImage: "person.2")
                    }
                    .disabled(model.isRestoringHistory)
                    .accessibilityIdentifier("history-family-button")
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }.disabled(model.isRestoringHistory)
                }
            }
        }
        .interactiveDismissDisabled(model.isRestoringHistory)
        .fileImporter(isPresented: $importing, allowedContentTypes: [.json]) { result in
            let target = importTarget
            switch result {
            case .success(let url):
                switch target {
                case .backup: Task { await prepareRestore(url) }
                case .checkup(let id): Task { await importCheckup(url, for: id) }
                }
            case .failure(let error):
                guard (error as? CocoaError)?.code != .userCancelled else { return }
                switch target {
                case .backup: restoreError = error.localizedDescription
                case .checkup: checkupError = error.localizedDescription
                }
            }
        }
        .sheet(item: $presentedCheckup) { receipt in
            if let checkup = receipt.checkup { StoredCheckupSheet(checkup: checkup) }
        }
        .alert("Could not import check-up", isPresented: Binding(
            get: { checkupError != nil },
            set: { if !$0 { checkupError = nil } }
        )) {
            Button("OK", role: .cancel) { checkupError = nil }
        } message: {
            Text(checkupError ?? "")
        }
        .fileExporter(isPresented: $exporting, document: exported?.document,
                      contentType: exported?.type ?? .data, defaultFilename: exported?.name) { result in
            if case .failure(let error) = result, (error as? CocoaError)?.code != .userCancelled {
                exportError = "The file could not be saved."
            }
            exported = nil
        }
    }

    private var backupSection: some View {
        Section {
            if model.canExportHistory {
                Button("Export history backup", systemImage: "square.and.arrow.up") { exportHistory() }
                    .accessibilityIdentifier("export-history-backup")
            }
            Button("Restore history backup", systemImage: "square.and.arrow.down") {
                restoreError = nil
                restoreResult = nil
                importTarget = .backup
                importing = true
            }
            .disabled(!model.canRestoreHistory)
            .accessibilityIdentifier("restore-history-backup")
            if model.isRestoringHistory && restorePreview == nil {
                ProgressView("Checking backup…")
            } else if !model.canRestoreHistory && !model.isRestoringHistory && model.historyError == nil {
                Text("Finish any active session or search and disconnect the brush before restoring.")
                    .font(.footnote).foregroundStyle(.secondary)
            }
            if let result = restoreResult {
                LabeledContent("People added", value: String(result.peopleAdded))
                LabeledContent("Observed sessions added", value: String(result.observationsAdded))
                LabeledContent("Stored recordings added", value: String(result.recordingsAdded))
                if result.checkupsAdded > 0 {
                    LabeledContent("Check-up scores added", value: String(result.checkupsAdded))
                }
            }
            if let error = restoreError { Text(error).foregroundStyle(.secondary) }
        } header: {
            Text("History backup")
        } footer: {
            if model.canExportHistory {
                Text("Export includes all people, assignments, and saved brushings in this app.")
            }
        }
    }

    private func prepareRestore(_ url: URL) async {
        guard !model.isRestoringHistory else { return }
        do {
            let snapshot = try await model.prepareHistoryRestore(url)
            restorePreview = HistoryRestorePreview(name: url.lastPathComponent, snapshot: snapshot)
        } catch {
            restoreError = error.localizedDescription
        }
    }

    private func importCheckup(_ url: URL, for id: String) async {
        do {
            presentedCheckup = try await model.importStoredCheckup(url, for: id)
        } catch {
            if !(error is CancellationError) { checkupError = error.localizedDescription }
        }
    }

    private func restoreReview(_ preview: HistoryRestorePreview) -> some View {
        List {
            Section("In this backup") {
                Text(verbatim: preview.name).font(.headline)
                LabeledContent("People", value: String(preview.snapshot.family.people.count))
                LabeledContent("Observed sessions", value: String(preview.snapshot.observations.count))
                LabeledContent("Stored recordings", value: String(preview.snapshot.recordings.count))
                let scored = preview.snapshot.recordings.filter { $0.checkup != nil }.count
                if scored > 0 {
                    LabeledContent("Check-up scores", value: String(scored))
                }
            }
            if !preview.snapshot.warnings.isEmpty {
                Section("Warnings from the backup") {
                    ForEach(preview.snapshot.warnings.indices, id: \.self) { index in
                        Text(verbatim: preview.snapshot.warnings[index])
                    }
                }
            }
            Section {
                Text("Restore adds missing people and brushings. Existing records keep their assignments.")
                Text("Brushes keep their original IDs. To use a brush on this iPhone, connect it from the coach and check its person in Family.")
                if let error = restoreError { Text(error).foregroundStyle(.secondary) }
                if model.isRestoringHistory {
                    ProgressView("Restoring history…")
                } else {
                    Button("Restore missing history") { Task { await applyRestore(preview.snapshot) } }
                        .disabled(!model.canRestoreHistory)
                        .accessibilityIdentifier("confirm-history-restore")
                }
            }
        }
        .navigationTitle("Review backup")
        .navigationBarTitleDisplayMode(.inline)
        .navigationBarBackButtonHidden(model.isRestoringHistory)
    }

    private func applyRestore(_ snapshot: PortableHistorySnapshot) async {
        guard !model.isRestoringHistory else { return }
        restoreError = nil
        do {
            restoreResult = try await model.restoreHistory(snapshot)
            restorePreview = nil
        } catch {
            restoreError = error.localizedDescription
        }
    }

    private func exportHistory() {
        exportError = nil
        do {
            let data = try model.exportHistory()
            let day = Date.now.formatted(.iso8601.year().month().day().dateSeparator(.dash))
            exported = HistoryExport(document: HistoryDocument(contents: data), type: .json,
                                     name: "hum-coach-history-\(day)")
            exporting = true
        } catch {
            exportError = error.localizedDescription
        }
    }

    private func knownPerson(_ id: UUID?) -> UUID? {
        guard let id, model.family.people.contains(where: { $0.id == id }) else { return nil }
        return id
    }

    private var emptyMessage: String {
        switch filter {
        case .all: return "No completed brushings yet"
        case .unassigned: return "No unassigned brushings"
        case .person(let id): return "No brushings for \(model.family.displayName(for: id) ?? "this person")"
        }
    }

    private func storedRow(_ receipt: StoredBrushingReceipt) -> some View {
        let timing = receipt.timing
        return VStack(alignment: .leading, spacing: 6) {
            LabeledContent("\(receipt.brushName) · \(receipt.brushID.uuidString.suffix(4))",
                           value: timing?.motorSeconds.map(storedClockText) ?? "—")
            if let timestamp = timing?.timestamp {
                Text(timestamp.formatted(date: .abbreviated, time: .shortened))
                    .font(.footnote)
                    .foregroundStyle(.secondary)
            } else {
                Text("Original saved. Timing is unavailable for this file format.")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
            }
            if let modelCode = receipt.brushModelCode {
                Text(BrushAdvertisement.modelName(for: modelCode) ?? "Brush model code \(modelCode)")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
            }
            PersonAssignmentPicker(family: model.family, selection: Binding(
                get: { knownPerson(model.family.storedAssignments[receipt.id]) },
                set: { model.assignStored(receipt.id, to: $0) }))
            if let checkup = receipt.checkup {
                Button("View check-up · \(checkup.coveragePercent)%", systemImage: "chart.bar") {
                    presentedCheckup = receipt
                }
                .buttonStyle(.borderless)
                .accessibilityIdentifier("open-stored-checkup")
            } else if receipt.acceptsHE1Checkup, timing?.motorSeconds != nil {
                Button("Import check-up JSON", systemImage: "square.and.arrow.down") {
                    checkupError = nil
                    importTarget = .checkup(receipt.id)
                    importing = true
                }
                .buttonStyle(.borderless)
                .disabled(!model.canImportStoredCheckup)
                .accessibilityIdentifier("import-stored-checkup")
            }
            Button("Export original file", systemImage: "square.and.arrow.up") {
                exportError = nil
                exported = HistoryExport(document: HistoryDocument(contents: receipt.frame), type: .data,
                                         name: receipt.exportName)
                exporting = true
            }
            .buttonStyle(.borderless)
        }
    }
}

private enum HistoryImportTarget {
    case backup
    case checkup(String)
}

private struct StoredCheckupSheet: View {
    @Environment(\.dismiss) private var dismiss
    let checkup: StoredCheckup

    var body: some View {
        NavigationStack {
            List {
                Section {
                    LabeledContent("Estimated coverage", value: "\(checkup.coveragePercent)%")
                    LabeledContent("Motor-on time", value: seconds(checkup.motorOnMilliseconds))
                    LabeledContent("Model-processed duration", value: seconds(checkup.modelDurationMilliseconds))
                } footer: {
                    Text("Colgate Connect 2.27.0 model · Default five-second goal per surface")
                }
                Section("Model-assigned surface times") {
                    ForEach(checkup.surfaces) { surface in
                        let passes = surface.passCount == 1 ? "1 pass" : "\(surface.passCount) passes"
                        LabeledContent(surface.label, value: "\(seconds(surface.effectiveMilliseconds)) · \(passes)")
                            .accessibilityIdentifier("checkup-surface-\(surface.id)")
                    }
                }
            }
            .navigationTitle("Stored check-up")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }
                }
            }
        }
    }

    private func seconds(_ milliseconds: Int) -> String {
        (Double(milliseconds) / 1_000).formatted(.number.precision(.fractionLength(0...3))) + " s"
    }
}

private struct HistoryRestorePreview {
    let name: String
    let snapshot: PortableHistorySnapshot
}

private enum HistoryPersonFilter: Hashable {
    case all
    case unassigned
    case person(UUID)

    func includes(_ id: UUID?) -> Bool {
        switch self {
        case .all: return true
        case .unassigned: return id == nil
        case .person(let selected): return id == selected
        }
    }
}

private struct HistoryExport {
    let document: HistoryDocument
    let type: UTType
    let name: String
}

struct HistoryDocument: FileDocument {
    static let readableContentTypes: [UTType] = [.data, .json]
    let contents: Data

    init(contents: Data) { self.contents = contents }

    init(configuration: ReadConfiguration) throws {
        guard let data = configuration.file.regularFileContents else { throw CocoaError(.fileReadCorruptFile) }
        contents = data
    }

    func fileWrapper(configuration: WriteConfiguration) throws -> FileWrapper {
        FileWrapper(regularFileWithContents: contents)
    }
}

private func clockText(_ seconds: TimeInterval) -> String {
    guard seconds.isFinite, (0...Double(Int32.max)).contains(seconds) else { return "—" }
    let whole = Int(seconds)
    return "\(whole / 60)" + String(format: ":%02d", whole % 60)
}

private func storedClockText(_ seconds: TimeInterval) -> String {
    let time = clockText(seconds)
    return seconds.truncatingRemainder(dividingBy: 1) == 0.5 ? time + ".5" : time
}
