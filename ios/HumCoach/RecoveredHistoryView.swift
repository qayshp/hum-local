import SwiftUI
import UniformTypeIdentifiers

@MainActor
struct RecoveredHistoryView: View {
    private let store = RecoveredHistoryStore()
    @State private var reports: [StoredRecoveredHistory] = []
    @State private var warnings: [String] = []
    @State private var operation: Operation? = .loading
    @State private var showsFiles = false
    @State private var message: String?
    @State private var errorMessage: String?

    private enum Operation {
        case loading, importing
    }

    var body: some View {
        List {
            Section {
                Button("Import recovery report", systemImage: "square.and.arrow.down") {
                    showsFiles = true
                }
                .disabled(operation != nil)
                .accessibilityIdentifier("import-recovered-history")
                if operation == .importing { ProgressView("Importing report…") }
                if let message { Text(message).foregroundStyle(.secondary) }
                if let errorMessage {
                    Text(verbatim: errorMessage).foregroundStyle(.secondary)
                }
            } footer: {
                Text("Choose a Colgate recovery report in JSON format. Importing a new report from the same source refreshes the saved copy.")
            }

            Section {
                if operation == .loading {
                    ProgressView("Loading reports…")
                } else if reports.isEmpty {
                    Text("No recovery reports saved.").foregroundStyle(.secondary)
                }
                ForEach(reports) { report in
                    NavigationLink {
                        RecoveredReportView(report: report)
                    } label: {
                        VStack(alignment: .leading, spacing: 4) {
                            Text(verbatim: report.document.sourceFile).lineLimit(2)
                            LabeledContent("Brushing records", value: report.document.records.count.formatted())
                                .font(.footnote)
                                .foregroundStyle(.secondary)
                            LabeledContent("Source ID", value: String(report.id.prefix(12)))
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }
                    }
                }
            } header: {
                Text("Saved reports")
            } footer: {
                Text("Use each report’s export to keep a copy in Files. The Hum Local history backup covers the app’s own brushing records.")
            }

            if !warnings.isEmpty {
                Section("Report notices") {
                    ForEach(warnings.indices, id: \.self) { index in
                        Text(verbatim: warnings[index])
                    }
                }
            }
        }
        .navigationTitle("Recovered Colgate history")
        .navigationBarTitleDisplayMode(.inline)
        .task { await loadReports() }
        .fileImporter(isPresented: $showsFiles, allowedContentTypes: [.json]) { result in
            switch result {
            case .success(let url):
                Task { await importReport(url) }
            case .failure(let error):
                if (error as? CocoaError)?.code != .userCancelled {
                    message = nil
                    errorMessage = error.localizedDescription
                }
            }
        }
    }

    private func loadReports() async {
        guard operation == .loading else { return }
        defer { operation = nil }
        do {
            let library = try await Task.detached(priority: .userInitiated) { [store] in
                try store.listReports()
            }.value
            reports = library.reports
            warnings = library.warnings
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    private func importReport(_ url: URL) async {
        guard operation == nil else { return }
        operation = .importing
        message = nil
        errorMessage = nil
        defer { operation = nil }
        do {
            let report = try await Task.detached(priority: .userInitiated) { [store] in
                let accessing = url.startAccessingSecurityScopedResource()
                defer { if accessing { url.stopAccessingSecurityScopedResource() } }
                return try store.importReport(from: url)
            }.value
            if let index = reports.firstIndex(where: { $0.id == report.id }) {
                reports[index] = report
                message = "Recovery report refreshed."
            } else {
                reports.append(report)
                message = "Recovery report imported."
            }
            if !warnings.isEmpty {
                let library = try await Task.detached(priority: .userInitiated) { [store] in
                    try store.listReports()
                }.value
                reports = library.reports
                warnings = library.warnings
            }
        } catch {
            errorMessage = error.localizedDescription
        }
    }
}

private enum RecoveredPersonFilter: Hashable {
    case all, unassigned, person(String)
}

private struct RecoveredSelectionSummary: Sendable {
    var dateRange: ClosedRange<String>?
    var sessionsWithSurfaceMeasurements = 0

    mutating func add(day: String?, hasSurfaceMeasurements: Bool) {
        if let day {
            dateRange = min(dateRange?.lowerBound ?? day, day)...max(dateRange?.upperBound ?? day, day)
        }
        if hasSurfaceMeasurements { sessionsWithSurfaceMeasurements += 1 }
    }
}

private struct RecoveredPeopleIndex: Sendable {
    let people: [String]
    private let records: [RecoveredBrushing]
    private let recordsByPerson: [String: [RecoveredBrushing]]
    private let unassigned: [RecoveredBrushing]
    private let summaries: [RecoveredPersonFilter: RecoveredSelectionSummary]

    init(records: [RecoveredBrushing]) {
        let ordered = Self.withNewestFirst(records)
        var recordsByPerson: [String: [RecoveredBrushing]] = [:]
        var unassigned: [RecoveredBrushing] = []
        var summaries: [RecoveredPersonFilter: RecoveredSelectionSummary] = [:]
        let dayFormatter = DateFormatter()
        dayFormatter.calendar = Calendar(identifier: .gregorian)
        dayFormatter.locale = Locale(identifier: "en_US_POSIX")
        dayFormatter.timeZone = .gmt
        dayFormatter.dateFormat = "yyyy-MM-dd"

        func calendarDay(_ value: String?) -> String? {
            guard let value else { return nil }
            let day = String(value.prefix(10))
            guard day.count == 10, value.count == 10 || value.dropFirst(10).first == "T",
                  let date = dayFormatter.date(from: day), dayFormatter.string(from: date) == day else { return nil }
            return day
        }

        for record in ordered {
            let filter: RecoveredPersonFilter
            if let person = record.person {
                recordsByPerson[person, default: []].append(record)
                filter = .person(person)
            } else {
                unassigned.append(record)
                filter = .unassigned
            }
            // Prefer Colgate's assigned day and preserve the calendar day in any fallback timestamp.
            let day = calendarDay(record.assignedDate) ?? calendarDay(record.createdByUserAt)
                ?? calendarDay(record.endDate)
            let hasMeasurements = record.coverageStatus == .decoded
                && record.surfaces.contains { $0.effectiveMS != nil }
            summaries[.all, default: RecoveredSelectionSummary()].add(day: day, hasSurfaceMeasurements: hasMeasurements)
            summaries[filter, default: RecoveredSelectionSummary()].add(day: day, hasSurfaceMeasurements: hasMeasurements)
        }
        self.records = ordered
        self.people = recordsByPerson.keys.sorted { $0.localizedStandardCompare($1) == .orderedAscending }
        self.recordsByPerson = recordsByPerson
        self.unassigned = unassigned
        self.summaries = summaries
    }

    func records(for filter: RecoveredPersonFilter) -> [RecoveredBrushing] {
        switch filter {
        case .all: return records
        case .unassigned: return unassigned
        case .person(let name): return recordsByPerson[name] ?? []
        }
    }

    func summary(for filter: RecoveredPersonFilter) -> RecoveredSelectionSummary {
        summaries[filter] ?? RecoveredSelectionSummary()
    }

    private static func withNewestFirst(_ records: [RecoveredBrushing]) -> [RecoveredBrushing] {
        let wholeSeconds = ISO8601DateFormatter()
        let fractionalSeconds = ISO8601DateFormatter()
        fractionalSeconds.formatOptions.insert(.withFractionalSeconds)
        func instant(_ value: String?) -> Date? {
            guard let value, value.contains("T"),
                  value.hasSuffix("Z") || value.range(of: #"[+-][0-9]{2}:?[0-9]{2}\z"#,
                                                       options: .regularExpression) != nil else { return nil }
            return fractionalSeconds.date(from: value) ?? wholeSeconds.date(from: value)
        }
        var dated: [(record: RecoveredBrushing, date: Date, index: Int)] = []
        var undated: [RecoveredBrushing] = []
        for (index, record) in records.enumerated() {
            if let date = instant(record.createdByUserAt) ?? instant(record.assignedDate) ?? instant(record.endDate) {
                dated.append((record, date, index))
            } else {
                undated.append(record)
            }
        }
        dated.sort { lhs, rhs in
            lhs.date == rhs.date ? lhs.index < rhs.index : lhs.date > rhs.date
        }
        return dated.map(\.record) + undated
    }
}

@MainActor
private struct RecoveredReportView: View {
    let report: StoredRecoveredHistory
    @State private var index: RecoveredPeopleIndex?
    @State private var filter = RecoveredPersonFilter.all
    @State private var readingExport = false
    @State private var exporting = false
    @State private var exportDocument: HistoryDocument?
    @State private var exportError: String?

    var body: some View {
        List {
            Section {
                LabeledContent("Source file") { Text(verbatim: report.document.sourceFile) }
                Button("Export recovery report", systemImage: "square.and.arrow.up") {
                    Task { await prepareExport() }
                }
                .disabled(readingExport)
                .accessibilityIdentifier("export-recovered-history")
                if readingExport { ProgressView("Preparing report…") }
                if let exportError { Text(verbatim: exportError).foregroundStyle(.secondary) }
            }

            if let index {
                let records = index.records(for: filter)
                let summary = index.summary(for: filter)
                Section {
                    Picker("Show brushings", selection: $filter) {
                        Text("All").tag(RecoveredPersonFilter.all)
                        Text("Unassigned").tag(RecoveredPersonFilter.unassigned)
                        ForEach(index.people, id: \.self) { person in
                            Text(verbatim: person).tag(RecoveredPersonFilter.person(person))
                        }
                    }
                    .pickerStyle(.menu)
                    .accessibilityIdentifier("recovered-history-person-filter")
                    LabeledContent("Sessions", value: records.count.formatted())
                        .accessibilityIdentifier("recovered-history-session-count")
                    LabeledContent("Date range") {
                        if let range = summary.dateRange {
                            if range.lowerBound == range.upperBound {
                                Text(verbatim: range.lowerBound)
                            } else {
                                Text("\(range.lowerBound) to \(range.upperBound)")
                            }
                        } else {
                            Text("Unavailable")
                        }
                    }
                    .accessibilityIdentifier("recovered-history-date-range")
                    LabeledContent("Sessions with surface measurements",
                                   value: summary.sessionsWithSurfaceMeasurements.formatted())
                        .accessibilityIdentifier("recovered-history-surface-session-count")
                }

                Section {
                    if records.isEmpty {
                        Text("No brushings in this selection.").foregroundStyle(.secondary)
                    }
                    ForEach(records) { record in
                        NavigationLink {
                            RecoveredBrushingView(record: record)
                        } label: {
                            RecoveredBrushingRow(record: record)
                        }
                        .accessibilityIdentifier("recovered-brushing-\(record.realmRow)")
                    }
                } header: {
                    Text("Brushings")
                } footer: {
                    Text("Newest dated records appear first when the source includes a time zone.")
                }
            } else {
                ProgressView("Loading brushings…")
            }
        }
        .navigationTitle("Recovery report")
        .navigationBarTitleDisplayMode(.inline)
        .task {
            guard index == nil else { return }
            let records = report.document.records
            index = await Task.detached(priority: .userInitiated) {
                RecoveredPeopleIndex(records: records)
            }.value
        }
        .fileExporter(isPresented: $exporting, document: exportDocument,
                      contentType: .json, defaultFilename: "colgate-recovered-\(report.id.prefix(12)).json") { result in
            if case .failure(let error) = result, (error as? CocoaError)?.code != .userCancelled {
                exportError = error.localizedDescription
            }
            exportDocument = nil
        }
    }

    private func prepareExport() async {
        guard !readingExport else { return }
        readingExport = true
        exportError = nil
        defer { readingExport = false }
        do {
            let url = report.fileURL
            let data = try await Task.detached(priority: .userInitiated) {
                try Data(contentsOf: url)
            }.value
            exportDocument = HistoryDocument(contents: data)
            exporting = true
        } catch {
            exportError = error.localizedDescription
        }
    }
}

private struct RecoveredBrushingRow: View {
    let record: RecoveredBrushing

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            RecoveredPersonName(person: record.person)
            if let created = record.createdByUserAt {
                date("Created by user", value: created)
            } else if let assigned = record.assignedDate {
                date("Assigned date", value: assigned)
            } else if let ended = record.endDate {
                date("End date", value: ended)
            } else if let timestamp = record.reportedTimestamp {
                date("Reported timestamp", value: timestamp)
            }
            LabeledContent("Realm row", value: record.realmRow.formatted())
                .font(.caption)
                .foregroundStyle(.secondary)
        }
    }

    private func date(_ label: LocalizedStringKey, value: String) -> some View {
        LabeledContent(label) { Text(verbatim: value) }
            .font(.footnote)
            .foregroundStyle(.secondary)
    }
}

private struct RecoveredPersonName: View {
    let person: String?

    var body: some View {
        if let person {
            Text(verbatim: person)
        } else {
            Text("Unassigned")
        }
    }
}

private struct RecoveredBrushingView: View {
    let record: RecoveredBrushing

    var body: some View {
        List {
            Section("Source") {
                LabeledContent("Person") { RecoveredPersonName(person: record.person) }
                LabeledContent("Realm row", value: record.realmRow.formatted())
                LabeledContent("Source line", value: record.sourceLine.formatted())
                if let profile = record.profile {
                    field("Colgate profile type", profile.type)
                    field("Colgate profile value", profile.value)
                }
            }

            Section("Dates as recorded") {
                field("Created by user", record.createdByUserAt)
                field("Assigned date", record.assignedDate)
                field("End date", record.endDate)
                field("Reported timestamp", record.reportedTimestamp)
            }

            Section("Brushing measurements") {
                LabeledContent("Duration (converted from ms)") {
                    RecoveredSurfaceTime(milliseconds: record.durationMS)
                }
                field("Reported duration (unit unknown)", record.reportedDuration)
                field("Reported check-up average", record.reportedCheckupAverage)
                LabeledContent("Surface coverage") {
                    switch record.coverageStatus {
                    case .absent: Text("Missing")
                    case .unsupported: Text("Unsupported format")
                    case .decoded: Text("Recovered")
                    }
                }
            }

            if record.coverageStatus == .decoded {
                Section("Time by surface") {
                    let surfaces = Dictionary(uniqueKeysWithValues: record.surfaces.map { ($0.zone, $0) })
                    ForEach(SurfacePrompt.sequence) { prompt in
                        RecoveredSurfaceRow(label: prompt.label, surface: surfaces[prompt.zone])
                            .accessibilityIdentifier("recovered-surface-\(prompt.zone)")
                    }
                }
            }
        }
        .navigationTitle("Recovered brushing")
        .navigationBarTitleDisplayMode(.inline)
    }

    private func field(_ label: LocalizedStringKey, _ value: String?) -> some View {
        LabeledContent(label) {
            if let value {
                Text(verbatim: value).textSelection(.enabled)
            } else {
                Text("Missing")
            }
        }
    }
}

private struct RecoveredSurfaceRow: View {
    let label: String
    let surface: RecoveredSurface?

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(verbatim: label)
            Group {
                LabeledContent("Effective time") {
                    RecoveredSurfaceTime(milliseconds: surface?.effectiveMS)
                }
                LabeledContent("Expected time") {
                    RecoveredSurfaceTime(milliseconds: surface?.expectedMS)
                }
                LabeledContent("Passes") {
                    if let passes = surface?.passCount {
                        Text(passes.formatted())
                    } else {
                        Text("Missing")
                    }
                }
            }
            .font(.footnote)
            .foregroundStyle(.secondary)
        }
    }
}

private struct RecoveredSurfaceTime: View {
    let milliseconds: Double?

    var body: some View {
        if let milliseconds, milliseconds.isFinite, milliseconds >= 0 {
            let seconds = milliseconds / 1_000
            let value = seconds.formatted(.number.precision(.significantDigits(1...12)))
            Text("\(value) s")
        } else {
            Text("Missing")
        }
    }
}
