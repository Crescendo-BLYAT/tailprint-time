import SwiftUI

/// The print screen, used by the app and by the Share sheet.
/// The same list as the server's (app/tailprint/papers.py).
private let paperSizes: [(String, String)] = [
    ("a4", "A4"),
    ("letter", "Letter"),
    ("legal", "Legal"),
    ("f4", "F4"),
    ("a3", "A3"),
    ("a5", "A5"),
    ("folio", "Folio (8.5×13 in)"),
    ("a6", "A6"),
    ("b4", "B4"),
    ("b5", "B5"),
    ("b6", "B6"),
    ("jis-b4", "B4 (JIS)"),
    ("jis-b5", "B5 (JIS)"),
    ("jis-b6", "B6 (JIS)"),
    ("executive", "Executive"),
    ("statement", "Statement"),
    ("tabloid", "Tabloid"),
    ("quarto", "Quarto"),
    ("16k", "16K"),
    ("32k", "32K"),
    ("big-32k", "Big 32K"),
    ("4x6", "4×6 in"),
    ("5x7", "5×7 in"),
    ("postcard", "Japanese postcard"),
    ("env-dl", "Envelope DL"),
    ("env-c4", "Envelope C4"),
    ("env-c5", "Envelope C5"),
    ("env-c6", "Envelope C6"),
    ("env-c65", "Envelope C6/5"),
    ("env-6", "Envelope #6¾"),
    ("env-monarch", "Envelope Monarch"),
    ("env-9", "Envelope #9"),
    ("env-10", "Envelope #10"),
    ("env-11", "Envelope #11"),
    ("env-12", "Envelope #12"),
]

struct PrintView: View {
    @ObservedObject var store: Store
    let files: [PrintFile]
    let close: () -> Void

    @State private var serverID = ""
    @State private var printers: [String] = []
    @State private var options = PrintOptions()
    @State private var status = ""
    @State private var busy = false
    @State private var sent = false
    @State private var link = ""

    private var server: Server? { store.servers.first { $0.id == serverID } }

    var body: some View {
        NavigationStack {
            Form {
                Section(files.count == 1 ? "File" : "Files") {
                    ForEach(files) { Text($0.name).lineLimit(1) }
                }
                if store.servers.isEmpty {
                    Section("Add your server first") {
                        TextField("Paste the pairing link", text: $link)
                            .textInputAutocapitalization(.never).autocorrectionDisabled()
                        Button("Add server") {
                            if let s = Server.fromPairLink(link) { store.add(s); serverID = s.id }
                            else { status = "That isn't a TailPrint pairing link" }
                        }
                    }
                } else {
                    Section {
                        Picker("Server", selection: $serverID) {
                            ForEach(store.servers) { Text($0.name).tag($0.id) }
                        }
                        Picker("Printer", selection: $options.printer) {
                            ForEach(printers, id: \.self) { Text($0).tag($0) }
                        }
                    }
                    Section("Options") {
                        Stepper("Copies: \(options.copies)", value: $options.copies, in: 1...99)
                        Picker("Sides", selection: $options.duplex) {
                            Text("Single-sided").tag("")
                            Text("Two-sided (long edge)").tag("long")
                            Text("Two-sided (short edge)").tag("short")
                        }
                        Picker("Paper", selection: $options.paper) {
                            Text("Printer default").tag("")
                            ForEach(paperSizes, id: \.0) { Text($0.1).tag($0.0) }
                        }
                        Picker("Orientation", selection: $options.orientation) {
                            Text("Automatic").tag("")
                            Text("Portrait").tag("portrait")
                            Text("Landscape").tag("landscape")
                        }
                        Toggle("Black & white", isOn: $options.mono)
                        TextField("Pages: all (e.g. 1-3,5)", text: $options.pages)
                    }
                }
                if !status.isEmpty {
                    Section { Text(status).accessibilityIdentifier("status") }
                }
            }
            .navigationTitle("Print")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Close", action: close) }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Print") { Task { await send() } }
                        .disabled(busy || sent || printers.isEmpty || files.isEmpty)
                        .accessibilityIdentifier("printButton")
                }
            }
            .onAppear { if serverID.isEmpty { serverID = store.servers.first?.id ?? "" } }
            .task(id: serverID) { await load() }
        }
    }

    private func load() async {
        printers = []
        guard let s = server else { return }
        status = "Connecting to \(s.name)…"
        do {
            let list = try await API.printers(s)
            printers = list.printers
            options.printer = list.printers.contains(list.default) ? list.default : list.printers.first ?? ""
            status = list.printers.isEmpty ? "No printers enabled on \(s.name)" : ""
        } catch {
            status = "Can't reach \(s.name): \(error.localizedDescription). Is Tailscale on?"
        }
    }

    private func send() async {
        guard let s = server else { return }
        busy = true
        defer { busy = false }
        var warning: String?
        for (i, f) in files.enumerated() {
            status = "Sending \(i + 1) of \(files.count)…"
            do { warning = try await API.send(f, to: s, options) ?? warning }
            catch { status = "\(f.name): \(error.localizedDescription)"; return }
        }
        if let warning {  // stays on screen until you tap Close; sending again would print twice
            status = warning
            sent = true
            return
        }
        status = "Sent to \(options.printer) ✔"
        try? await Task.sleep(nanoseconds: 1_500_000_000)
        close()
    }
}
