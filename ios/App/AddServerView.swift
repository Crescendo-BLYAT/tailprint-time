import AVFoundation
import SwiftUI

struct AddServerView: View {
    @ObservedObject var store: Store
    @Environment(\.dismiss) private var dismiss

    @State private var link = ""
    @State private var name = ""
    @State private var address = ""
    @State private var token = ""
    @State private var error = ""
    @State private var scanning = false

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Button { scanning = true } label: { Label("Scan QR from computer", systemImage: "qrcode.viewfinder") }
                }
                Section("Pairing link") {
                    TextField("tailprint://pair?…", text: $link)
                }
                Section("Or enter the details") {
                    TextField("Name (e.g. Laptop)", text: $name)
                    TextField("Address (host:8631)", text: $address).keyboardType(.URL)
                    TextField("Token", text: $token)
                }
                if !error.isEmpty { Section { Text(error).foregroundStyle(.red) } }
            }
            .textInputAutocapitalization(.never)
            .autocorrectionDisabled()
            .navigationTitle("Add server")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) { Button("Add", action: add) }
            }
            .fullScreenCover(isPresented: $scanning) {
                QRScanner { code in
                    scanning = false
                    if let code { link = code; address = ""; add() }
                }
                .ignoresSafeArea()
            }
        }
    }

    private func add() {
        let server: Server?
        if !link.isEmpty {
            server = Server.fromPairLink(link)
            if server == nil { error = "That isn't a TailPrint pairing link"; return }
        } else if !address.isEmpty && !token.isEmpty {
            server = Server(name: name.isEmpty ? "Server" : name, url: address, token: token)
        } else {
            error = "Paste the pairing link, or fill in the address and token."
            return
        }
        store.add(server!)
        dismiss()
    }
}
