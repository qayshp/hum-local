import SwiftUI

@MainActor
struct BrushDetailsView: View {
    let model: CoachModel
    let brush: DiscoveredBrush
    @State private var confirmingClock = false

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
        }
        .navigationTitle("Brush details")
        .navigationBarTitleDisplayMode(.inline)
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
}
