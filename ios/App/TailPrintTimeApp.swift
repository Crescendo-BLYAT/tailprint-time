import SwiftUI

struct Job: Identifiable {
    let id = UUID()
    let files: [PrintFile]
}

@main
struct TailPrintTimeApp: App {
    @StateObject private var store = Store()
    @State private var job: Job?
    @State private var message = ""
    @State private var showShareDemo = false
    @Environment(\.scenePhase) private var phase

    var body: some Scene {
        WindowGroup {
            HomeView(store: store, job: $job)
                .onOpenURL { open($0) }
                .onChange(of: phase) { if $0 == .active { store.reload() } }
                .sheet(item: $job) { j in PrintView(store: store, files: j.files) { job = nil } }
                .alert("TailPrint Time", isPresented: .constant(!message.isEmpty)) {
                    Button("OK") { message = "" }
                } message: { Text(message) }
                .onAppear(perform: testHooks)
        }
    }

    private func open(_ url: URL) {
        if url.scheme == "tailprint" {
            if let s = Server.fromPairLink(url.absoluteString) { store.add(s); message = "Added \(s.name)" }
            else { message = "That isn't a TailPrint pairing link" }
        } else {
            do { job = Job(files: [try PrintFile.copy(of: url)]) }
            catch { message = error.localizedDescription }
        }
    }

    /// Lets the automated simulator test pair and open a file without a camera or the Files app.
    private func testHooks() {
        #if targetEnvironment(simulator)
        let env = ProcessInfo.processInfo.environment
        if let link = env["TP_PAIR"], let s = Server.fromPairLink(link) { store.add(s) }
        if env["TP_SAMPLE"] != nil || env["TP_SHARE"] != nil {
            let url = FileManager.default.temporaryDirectory.appendingPathComponent("Sample page.pdf")
            let page = CGRect(x: 0, y: 0, width: 595, height: 842)
            try? UIGraphicsPDFRenderer(bounds: page).writePDF(to: url) { c in
                c.beginPage()
                ("TailPrint Time sample" as NSString).draw(at: CGPoint(x: 60, y: 60), withAttributes: [
                    .font: UIFont.boldSystemFont(ofSize: 30)])
            }
            if env["TP_SHARE"] != nil {
                DispatchQueue.main.asyncAfter(deadline: .now() + 1) { presentShareSheet(url) }
            } else if let file = try? PrintFile.copy(of: url) {
                job = Job(files: [file])
            }
        }
        #endif
    }

    private func presentShareSheet(_ url: URL) {
        let scene = UIApplication.shared.connectedScenes.first as? UIWindowScene
        guard let root = scene?.keyWindow?.rootViewController else { return }
        let sheet = UIActivityViewController(activityItems: [url], applicationActivities: nil)
        sheet.popoverPresentationController?.sourceView = root.view
        sheet.popoverPresentationController?.sourceRect = CGRect(x: root.view.bounds.midX, y: 200, width: 1, height: 1)
        root.present(sheet, animated: true)
    }
}
