import SwiftUI

@MainActor
struct FamilyView: View {
    let model: CoachModel
    @State private var newName = ""
    @FocusState private var enteringName: Bool

    var body: some View {
        Form {
            Section("Add a person") {
                TextField("Name or nickname", text: $newName)
                    .textInputAutocapitalization(.words)
                    .autocorrectionDisabled()
                    .focused($enteringName)
                    .submitLabel(.done)
                    .onSubmit { addPerson() }
                    .accessibilityIdentifier("family-add-name")
                Button("Add person", action: addPerson)
                    .disabled(newName.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                    .accessibilityIdentifier("family-add")
            }

            Section {
                if model.connection.state == .ready, let brush = model.connection.connectedBrush {
                    Text("\(brush.name) · \(brush.id.uuidString.suffix(4))")
                    PersonAssignmentPicker(family: model.family, selection: Binding(
                        get: { model.family.brushAssignments[brush.id] },
                        set: { person in
                            guard model.canReadStoredBrushing, model.connection.connectedBrush?.id == brush.id else { return }
                            model.assignBrush(brush.id, to: person)
                        }))
                        .disabled(!model.canReadStoredBrushing)
                        .accessibilityIdentifier("family-brush-person")
                } else {
                    Text("Connect a brush from the coach to assign it.").foregroundStyle(.secondary)
                }
            } header: {
                Text("Connected brush")
            } footer: {
                Text("Choose a person while the brush is stopped. New brushings observed on this iPhone will use that person.")
            }

            if !model.family.people.isEmpty {
                Section("People") {
                    ForEach(model.family.people) { person in
                        NavigationLink {
                            RenamePersonView(model: model, person: person)
                        } label: {
                            Text(model.family.displayName(for: person.id) ?? person.name)
                        }
                    }
                }
            }
            if let error = model.familyError { Text(error).foregroundStyle(.secondary) }
        }
        .navigationTitle("Family")
        .navigationBarTitleDisplayMode(.inline)
    }

    private func addPerson() {
        guard model.addFamilyPerson(newName) else { return }
        newName = ""
        enteringName = false
    }
}

@MainActor
private struct RenamePersonView: View {
    @Environment(\.dismiss) private var dismiss
    let model: CoachModel
    let person: FamilyPerson
    @State private var name: String

    init(model: CoachModel, person: FamilyPerson) {
        self.model = model
        self.person = person
        _name = State(initialValue: person.name)
    }

    var body: some View {
        Form {
            Section {
                TextField("Name or nickname", text: $name)
                    .textInputAutocapitalization(.words)
                    .autocorrectionDisabled()
                    .submitLabel(.done)
                    .onSubmit { save() }
                Button("Save name", action: save)
                    .disabled(name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
            }
            if let error = model.familyError { Text(error).foregroundStyle(.secondary) }
        }
        .navigationTitle("Edit person")
    }

    private func save() {
        if model.renameFamilyPerson(person.id, to: name) { dismiss() }
    }
}

@MainActor
struct PersonAssignmentPicker: View {
    let family: FamilyProfiles
    @Binding var selection: UUID?

    var body: some View {
        Picker("Person", selection: $selection) {
            Text("Unassigned").tag(nil as UUID?)
            ForEach(family.people) { person in
                Text(family.displayName(for: person.id) ?? person.name).tag(Optional(person.id))
            }
        }
        .pickerStyle(.menu)
    }
}
