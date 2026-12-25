import PhotosUI
import SwiftUI
import UniformTypeIdentifiers

struct HomeView: View {
    @ObservedObject var store: Store
    @Binding var job: Job?

    @Environment(\.scenePhase) private var phase
    @State private var status: [String: String] = [:]
    @State private var adding = false
    @State private var importing = false
    @State private var photos: [PhotosPickerItem] = []

    private let links = [("kofi", "Ko-fi", "https://ko-fi.com/coffeetime_with_crescendo"),
                         ("paypal", "PayPal", "https://paypal.me/CrescendoCoffeeTime"),
                         ("reddit", "Reddit", "https://www.reddit.com/user/Crescendo_BLYAT/")]

    var body: some View {
        NavigationStack {
            List {
                Section {
                    Image("Logo").resizable().scaledToFit().frame(maxWidth: 220, maxHeight: 220)
                        .frame(maxWidth: .infinity)
                        .accessibilityLabel("TailPrint Time")
                        .listRowBackground(Color.clear)
                }
                Section("Servers") {
                    ForEach(store.servers) { s in
                        VStack(alignment: .leading, spacing: 2) {
                            Text(s.name).font(.headline)
                            Text(status[s.id] ?? "Checking…").font(.subheadline).foregroundStyle(.secondary)
                        }
                        .swipeActions { Button("Remove", role: .destructive) { store.remove(s) } }
                    }
                    Button { adding = true } label: { Label("Add server", systemImage: "plus") }
                }
                Section {
                    Button { importing = true } label: { Label("Print a file", systemImage: "doc") }
                    PhotosPicker(selection: $photos, maxSelectionCount: 10, matching: .images) {
                        Label("Print photos", systemImage: "photo")
                    }
                } footer: {
                    Text("From other apps, tap Share and choose TailPrint Time.")
                }
                Section("Support TailPrint Time") {
                    HStack(spacing: 10) {
                        ForEach(links, id: \.0) { image, name, address in
                            Link(destination: URL(string: address)!) {
                                Image(image).resizable().scaledToFit().frame(height: 26)
                                    .frame(maxWidth: .infinity, minHeight: 52)
                                    .background(Color.white, in: RoundedRectangle(cornerRadius: 14))
                            }
                            .accessibilityLabel(name)
                        }
                    }
                    .buttonStyle(.borderless)
                    .listRowInsets(EdgeInsets())
                    .listRowBackground(Color.clear)
                }
            }
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .principal) {
                    HStack(spacing: 6) {
                        Text("TailPrint").font(.headline)
                        Image("Printer").resizable().scaledToFit().frame(height: 30)
                        Text("Time").font(.headline)
                    }
                }
            }
            .refreshable { await check() }
            .task(id: store.servers) { await check() }
            .onChange(of: phase) { if $0 == .active { Task { await check() } } }
            .sheet(isPresented: $adding) { AddServerView(store: store) }
            .fileImporter(isPresented: $importing, allowedContentTypes: [.pdf, .image, .plainText, .rtf, .data],
                          allowsMultipleSelection: true) { result in
                let files = ((try? result.get()) ?? []).compactMap { try? PrintFile.copy(of: $0) }
                if !files.isEmpty { job = Job(files: files) }
            }
            .onChange(of: photos) { picked in
                guard !picked.isEmpty else { return }
                Task {
                    var files: [PrintFile] = []
                    for (i, item) in picked.enumerated() {
                        if let data = try? await item.loadTransferable(type: Data.self),
                           let file = try? PrintFile.image(data, name: "Photo \(i + 1)") { files.append(file) }
                    }
                    photos = []
                    if !files.isEmpty { job = Job(files: files) }
                }
            }
        }
    }

    private func check() async {
        for s in store.servers {
            var result = await describe(s)
            // the first request can fail while the network is still waking up, so try once more
            if result.hasPrefix("Offline"), !Task.isCancelled {
                try? await Task.sleep(nanoseconds: 2_000_000_000)
                result = await describe(s)
            }
            if Task.isCancelled { return }   // a newer check has replaced this one
            status[s.id] = result
        }
    }

    private func describe(_ s: Server) async -> String {
        do {
            let p = try await API.printers(s)
            return "Online · " + (p.printers.isEmpty ? "no printers shared" : p.printers.joined(separator: ", "))
        } catch {
            return "Offline · \(error.localizedDescription)"
        }
    }
}
