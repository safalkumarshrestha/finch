import SwiftUI
import AppIntents

struct FinchControl: Encodable, Identifiable {
    let id: String
    let name: String
    let role = "button"
    let scope = "iOS"
    let enabled = true
    let visible = true
}

struct FinchCatalog: Encodable {
    let format = "finch.screen.1"
    let source = "iOS"
    let controls = [FinchControl(id: "preview", name: "Preview Finch command"),
                    FinchControl(id: "note", name: "Save note"),
                    FinchControl(id: "task", name: "Prepare a Finch task"),
                    FinchControl(id: "report", name: "Open Finch expense report"),
                    FinchControl(id: "catalog", name: "List Finch actions")]
    func json() throws -> String {
        String(decoding: try JSONEncoder().encode(self), as: UTF8.self)
    }
}

struct ListActions: AppIntent {
    static var title: LocalizedStringResource = "List Finch actions"
    func perform() async throws -> some IntentResult & ReturnsValue<String> {
        let text = try FinchCatalog().json()
        return .result(value: text)
    }
}

struct PreviewCommand: AppIntent {
    static var title: LocalizedStringResource = "Preview Finch command"
    static var openAppWhenRun: Bool = true
    @Parameter(title: "Command") var command: String
    func perform() async throws -> some IntentResult {
        let input = command.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !input.isEmpty && input.utf16.count <= 4000 else { throw NoteBook.NoteError.invalidLength }
        UserDefaults.standard.set(input, forKey: "pendingPreview")
        return .result()
    }
}

struct PreviewTask: AppIntent {
    static var title: LocalizedStringResource = "Prepare a Finch task"
    static var openAppWhenRun: Bool = true
    @Parameter(title: "Task") var text: String
    @Parameter(title: "High priority", default: false) var priority: Bool
    func perform() async throws -> some IntentResult {
        let value = text.trimmingCharacters(in: .whitespacesAndNewlines)
        let command = (priority ? "Priority task: " : "Add task: ") + value
        guard !value.isEmpty && command.utf16.count <= 4000 else { throw NoteBook.NoteError.invalidLength }
        UserDefaults.standard.set(command, forKey: "pendingPreview")
        return .result()
    }
}

struct PreviewLedger: AppIntent {
    static var title: LocalizedStringResource = "Open Finch expense report"
    static var openAppWhenRun: Bool = true
    func perform() async throws -> some IntentResult {
        UserDefaults.standard.set("Expense report", forKey: "pendingPreview")
        return .result()
    }
}

struct SaveNote: AppIntent {
    static var title: LocalizedStringResource = "Save Finch note"
    @Parameter(title: "Note") var note: String
    func perform() async throws -> some IntentResult {
        try await NoteBook.shared.save(note)
        return .result()
    }
}
actor NoteBook {
    static let shared = NoteBook()
    func save(_ text: String) throws {
        let clean = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !clean.isEmpty && clean.count <= 4000 else { throw NoteError.invalidLength }
        var notes = UserDefaults.standard.stringArray(forKey: "notes") ?? []
        notes.insert(clean, at: 0)
        UserDefaults.standard.set(notes, forKey: "notes")
    }
    enum NoteError: LocalizedError {
        case invalidLength
        var errorDescription: String? { "Enter 1–4000 characters." }
    }
}
struct FinchShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(intent: PreviewCommand(), phrases: ["Preview a command in \(.applicationName)"],
                    shortTitle: "Preview command", systemImageName: "text.bubble")
        AppShortcut(intent: ListActions(), phrases: ["List actions in \(.applicationName)"],
                    shortTitle: "List actions", systemImageName: "list.bullet")
        AppShortcut(intent: PreviewTask(), phrases: ["Prepare a task in \(.applicationName)"],
                    shortTitle: "Prepare task", systemImageName: "checklist")
        AppShortcut(intent: PreviewLedger(), phrases: ["Open expense report in \(.applicationName)"],
                    shortTitle: "Expense report", systemImageName: "chart.bar")
        AppShortcut(intent: SaveNote(), phrases: ["Save a note in \(.applicationName)"],
                    shortTitle: "Save note", systemImageName: "note.text")
    }
}
@main struct FinchReader: App {
    var body: some Scene { WindowGroup { TabView { CommandView().tabItem { Label("Agent", systemImage: "bird") }; ReaderView().tabItem { Label("Shortcuts", systemImage: "list.bullet") } } } }
}
struct ReaderView: View {
    @Environment(\.scenePhase) var phase
    @State private var notes: [String] = []
    @State private var note = ""
    @State private var catalog = ""
    @State private var message = ""
    func reload() { notes = UserDefaults.standard.stringArray(forKey: "notes") ?? [] }
    var body: some View {
        NavigationStack {
            List {
                Section("This app only") {
                    Button("List Finch actions") { catalog = (try? FinchCatalog().json()) ?? "" }
                    if !catalog.isEmpty {
                        Text(catalog).textSelection(.enabled)
                        ShareLink(item: catalog)
                    }
                }
                Section("Local notes") {
                    TextField("New note", text: $note)
                    Button("Save note") {
                        Task {
                            do { try await NoteBook.shared.save(note); note = ""; message = ""; reload() }
                            catch { message = error.localizedDescription }
                        }
                    }
                    if !message.isEmpty { Text(message) }
                    ForEach(notes.indices, id: \.self) { i in Text(notes[i]) }
                }
            }.navigationTitle("Finch Reader")
        }.onAppear { reload() }.onChange(of: phase) { value in if value == .active { reload() } }
    }
}
