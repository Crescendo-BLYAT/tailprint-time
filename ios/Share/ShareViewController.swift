import SwiftUI
import UniformTypeIdentifiers

/// "TailPrint Time" in the Share sheet of Files, Photos, Safari, Mail...
@objc(ShareViewController)
final class ShareViewController: UIViewController {
    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .systemBackground
        Task { @MainActor in
            let files = await load()
            let root = PrintView(store: Store(), files: files) { [weak self] in
                self?.extensionContext?.completeRequest(returningItems: nil)
            }
            let host = UIHostingController(rootView: root)
            addChild(host)
            host.view.frame = view.bounds
            host.view.autoresizingMask = [.flexibleWidth, .flexibleHeight]
            view.addSubview(host.view)
            host.didMove(toParent: self)
        }
    }

    private func load() async -> [PrintFile] {
        let items = extensionContext?.inputItems as? [NSExtensionItem] ?? []
        var files: [PrintFile] = []
        for provider in items.flatMap({ $0.attachments ?? [] }) {
            // the first concrete file type the sender offers (not just "a URL")
            guard let type = provider.registeredTypeIdentifiers.first(where: {
                guard let t = UTType($0) else { return false }
                return t.conforms(to: .data) && !t.conforms(to: .url) || t.conforms(to: .image)
            }) ?? provider.registeredTypeIdentifiers.first(where: { UTType($0)?.conforms(to: .fileURL) == true })
            else { continue }
            if let file = await file(from: provider, type: type) { files.append(file) }
        }
        return files
    }

    private func file(from provider: NSItemProvider, type: String) async -> PrintFile? {
        if UTType(type)?.conforms(to: .fileURL) == true {
            return await withCheckedContinuation { done in
                _ = provider.loadObject(ofClass: URL.self) { url, _ in
                    done.resume(returning: url.flatMap { try? PrintFile.copy(of: $0) })
                }
            }
        }
        return await withCheckedContinuation { done in
            // the URL only lives until the callback returns, so copy inside it
            provider.loadFileRepresentation(forTypeIdentifier: type) { url, _ in
                done.resume(returning: url.flatMap { try? PrintFile.copy(of: $0) })
            }
        }
    }
}
