import SwiftUI

@MainActor
struct BrushDetailsView: View {
    let model: CoachModel
    let brush: DiscoveredBrush
    @State private var confirmingClock = false
    @State private var leftHanded = false
    @State private var exportingMotion = false
    @State private var motionDocument: HistoryDocument?
    @State private var motionExportError: String?

    private var isConnected: Bool {
        model.connection.state == .ready && model.connection.connectedBrush?.id == brush.id
    }

    private var status: String {
        guard isConnected else { return "Disconnected" }
        switch model.timer.phase {
        case .running: return "Connected · Motor running"
        case .paused: return "Connected · Brushing paused"
        default: return "Connected"
        }
    }

    var body: some View {
        List {
            Section {
                Text("\(brush.name) · \(brush.id.uuidString.suffix(4))").font(.headline)
                LabeledContent("Status", value: status)
            }
            if isConnected {
                Section("Brush information") {
                    if let details = model.brushDetails {
                        LabeledContent("Model", value: details.modelName ?? "Unidentified")
                        LabeledContent("Battery", value: details.battery?.displayText ?? "Unavailable")
                        if let versions = details.versions {
                            if versions.mode == .normal {
                                LabeledContent("Firmware", value: versions.firmware ?? "Unavailable")
                            } else {
                                LabeledContent("Bootloader", value: versions.bootloader ?? "Unavailable")
                            }
                            LabeledContent("Hardware", value: versions.hardware)
                        } else {
                            LabeledContent("Firmware", value: "Unavailable")
                        }
                    }
                    Button("Refresh details", systemImage: "arrow.clockwise") {
                        Task {
                            guard isConnected, model.canReadBrushDetails else { return }
                            await model.readBrushDetails()
                        }
                    }
                    .disabled(!model.canReadBrushDetails)
                    .accessibilityIdentifier("refresh-brush-details")
                }

                Section("Motion sensors") {
                    if let calibration = model.brushDetails?.calibration {
                        DisclosureGroup("Calibration values") {
                            Text(calibration.report)
                                .font(.footnote.monospacedDigit())
                                .textSelection(.enabled)
                        }
                    }
                    Button("Read sensor calibration") {
                        Task {
                            guard isConnected, model.canReadBrushCalibration else { return }
                            await model.readBrushCalibration()
                        }
                    }
                    .disabled(!model.canReadBrushCalibration)
                    .accessibilityIdentifier("read-brush-calibration")
                }

                Section {
                    Button("Set clock from this iPhone", systemImage: "clock") { confirmingClock = true }
                        .disabled(!model.canSyncBrushClock)
                        .accessibilityIdentifier("set-brush-clock")
                } header: {
                    Text("Brush clock")
                } footer: {
                    if model.canSyncBrushClock {
                        Text("The brush uses its own clock to date stored brushings.")
                    } else {
                        Text("To enable clock setting on a supported hum electric brush, stop it and refresh its details.")
                    }
                }
                if model.isReadingBrushDetails {
                    ProgressView("Reading from the brush…")
                } else if model.isSyncingBrushClock {
                    ProgressView("Setting the brush clock…")
                }
            }
            if let message = model.detailsMessage, isConnected || model.connection.connectedBrush == nil {
                Text(message).foregroundStyle(.secondary)
            }
            if brush.modelCode == BrushAdvertisement.he1ModelCode {
                motionTrialSection
            }
        }
        .navigationTitle("Brush details")
        .navigationBarTitleDisplayMode(.inline)
        .onDisappear { model.stopMotionTrial() }
        .fileExporter(isPresented: $exportingMotion, document: motionDocument,
                      contentType: .json, defaultFilename: "hum-motion-capture.json") { result in
            if case let .failure(error) = result { motionExportError = error.localizedDescription }
        }
        .onChange(of: model.canSyncBrushClock) { _, canSync in
            if !canSync { confirmingClock = false }
        }
        .alert("Set the clock on \(brush.name) · \(brush.id.uuidString.suffix(4))?", isPresented: $confirmingClock) {
            Button("Cancel", role: .cancel) {}
            Button("Set clock") {
                Task {
                    guard isConnected, model.canSyncBrushClock else { return }
                    await model.syncBrushClock()
                }
            }
        } message: {
            Text("This sets the date and time for future recordings on this brush. Its reply acknowledges the request. To verify the clock, compare a later recording with its known start time.")
        }
    }

    private var motionTrialSection: some View {
        Section {
            Toggle("Left-handed brushing", isOn: $leftHanded)
                .disabled(model.motionTrialPhase != nil || !isConnected)
            switch model.motionTrialPhase {
            case .starting:
                ProgressView("Preparing motion recording…")
                Button("Cancel", role: .cancel, action: model.stopMotionTrial)
            case .recording:
                LabeledContent(model.timer.phase == .running ? "Recording motion" : "Ready. Start your brush.",
                               value: "\(model.motionSampleCount) samples")
                Button("Stop recording", systemImage: "stop.circle", action: model.stopMotionTrial)
                    .accessibilityIdentifier("stop-motion-trial")
            case .stopping:
                ProgressView("Finishing motion recording…")
            case nil:
                Button("Record motion", systemImage: "record.circle") {
                    Task { await model.startMotionTrial(leftHanded: leftHanded) }
                }
                .disabled(!isConnected || !model.canStartMotionTrial)
                .accessibilityIdentifier("start-motion-trial")
                if let data = model.latestMotionCapture {
                    Button("Export latest motion recording", systemImage: "square.and.arrow.up") {
                        motionExportError = nil
                        motionDocument = HistoryDocument(contents: data)
                        exportingMotion = true
                    }
                    .accessibilityIdentifier("export-motion-trial")
                }
            }
            if let message = model.motionTrialMessage {
                Text(message).foregroundStyle(.secondary)
            }
            if let motionExportError {
                Text(motionExportError).foregroundStyle(.secondary)
            }
        } header: {
            Text("Motion trial")
        } footer: {
            Text("Keep the iPhone open and use one brushing surface for the trial. Export the latest recording before starting another.")
        }
    }
}
