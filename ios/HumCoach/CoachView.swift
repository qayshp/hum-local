import Foundation
import SwiftUI
import UniformTypeIdentifiers

@MainActor
struct CoachView: View {
    @Environment(\.scenePhase) private var scenePhase
    @State private var model = CoachModel()
    @State private var showsHistory = false

    private let mint = Color(red: 0.08, green: 0.43, blue: 0.34)
    private var needsTicks: Bool { model.isDemoRunning || model.timer.phase == .running }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 22) {
                    timerCard
                    areaGrid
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
                ToolbarItem(placement: .topBarTrailing) {
                    Button("History", systemImage: "clock.arrow.circlepath") { showsHistory = true }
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
    }

    private var instruction: String {
        switch model.timer.phase {
        case .idle:
            return model.connection.state == .ready ? "Ready. Start your brush." : "Two-minute timer"
        case .paused: return "Paused"
        case .running:
            if model.timer.reachedGoal { return "Two minutes complete" }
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
            Text(clockText(model.timer.elapsed))
                .font(.system(.largeTitle, design: .rounded, weight: .bold))
                .monospacedDigit()
                .contentTransition(.numericText())
                .accessibilityLabel("Observed motor time")
                .accessibilityValue(clockText(model.timer.elapsed))
                .accessibilityIdentifier("coach-clock")
            ProgressView(value: min(model.timer.elapsed, 120), total: 120)
                .accessibilityLabel("Two-minute goal")
            Text(model.isPractice ? "Simulated practice" : "Timed area cues")
                .font(.footnote)
                .foregroundStyle(.secondary)
        }
        .multilineTextAlignment(.center)
        .padding(22)
        .frame(maxWidth: .infinity)
        .background(.background, in: RoundedRectangle(cornerRadius: 24))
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
        if model.isDemoRunning {
            Button("Stop demo", action: model.stopDemo)
                .buttonStyle(.bordered)
        } else if model.isReadingStored {
            VStack(spacing: 12) {
                ProgressView("Reading stored brushing…")
                Button("Cancel", action: model.disconnect).buttonStyle(.bordered)
            }
        } else {
            VStack(alignment: .leading, spacing: 12) {
                switch model.connection.state {
                case .ready:
                    if let brush = model.connection.connectedBrush { Text(brushLabel(brush)).font(.headline) }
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
private struct HistorySheet: View {
    @Environment(\.dismiss) private var dismiss
    @State private var exporting = false
    @State private var exported: StoredBrushingReceipt?
    @State private var exportError: String?
    let model: CoachModel

    var body: some View {
        NavigationStack {
            List {
                if model.isReadingStored || model.connection.state == .ready || model.storedMessage != nil {
                    Section("On the brush") {
                        if model.isReadingStored {
                            ProgressView("Reading stored brushing…")
                            Button("Cancel", action: model.disconnect)
                        } else if model.canReadStoredBrushing {
                            Button("Save a stored brushing") { Task { await model.saveStoredBrushing() } }
                        } else if model.connection.state == .ready {
                            Text("Stop the brush before saving a stored brushing.").foregroundStyle(.secondary)
                        }
                        if let message = model.storedMessage { Text(message).foregroundStyle(.secondary) }
                    }
                }
                if model.history.isEmpty && model.storedHistory.isEmpty {
                    Text("No completed brushings yet")
                        .foregroundStyle(.secondary)
                        .accessibilityIdentifier("history-empty")
                }
                if !model.history.isEmpty {
                    Section("Observed on this iPhone") {
                        ForEach(model.history) { record in
                            VStack(alignment: .leading, spacing: 4) {
                                LabeledContent("\(record.brushName) · \(record.brushID.uuidString.suffix(4))",
                                               value: clockText(record.motorSeconds))
                                Text(record.observedStart.formatted(date: .abbreviated, time: .shortened))
                                    .font(.footnote)
                                    .foregroundStyle(.secondary)
                            }
                        }
                    }
                }
                if !model.storedHistory.isEmpty {
                    Section("Saved from a brush") {
                        ForEach(model.storedHistory) { receipt in
                            storedRow(receipt)
                        }
                    }
                }
                if let error = model.historyError { Text(error).foregroundStyle(.secondary) }
                if let error = model.storedArchiveError { Text(error).foregroundStyle(.secondary) }
                if let error = exportError { Text(error).foregroundStyle(.secondary) }
            }
            .navigationTitle("History")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } }
            }
        }
        .fileExporter(isPresented: $exporting, document: exported.map { BrushFrameDocument(frame: $0.frame) },
                      contentType: .data, defaultFilename: exported?.exportName) { result in
            if case .failure(let error) = result, (error as? CocoaError)?.code != .userCancelled {
                exportError = "The recording could not be exported."
            }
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
            Button("Export original file", systemImage: "square.and.arrow.up") {
                exportError = nil
                exported = receipt
                exporting = true
            }
            .buttonStyle(.borderless)
        }
    }
}

private struct BrushFrameDocument: FileDocument {
    static let readableContentTypes: [UTType] = [.data]
    let frame: Data

    init(frame: Data) { self.frame = frame }

    init(configuration: ReadConfiguration) throws {
        guard let data = configuration.file.regularFileContents else { throw CocoaError(.fileReadCorruptFile) }
        frame = data
    }

    func fileWrapper(configuration: WriteConfiguration) throws -> FileWrapper {
        FileWrapper(regularFileWithContents: frame)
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
