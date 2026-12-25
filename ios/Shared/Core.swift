import Foundation
import UniformTypeIdentifiers
import UIKit

struct Server: Codable, Identifiable, Hashable {
    var name: String
    var url: String
    var token: String
    var id: String { name.lowercased() }

    var base: String {
        let u = url.trimmingCharacters(in: CharacterSet(charactersIn: "/ \n"))
        return u.hasPrefix("http://") || u.hasPrefix("https://") ? u : "http://\(u)"
    }

    /// tailprint://pair?name=..&url=host:port&token=..  (from the server's Status page)
    static func fromPairLink(_ text: String) -> Server? {
        guard let c = URLComponents(string: text.trimmingCharacters(in: .whitespacesAndNewlines)),
              c.scheme == "tailprint" else { return nil }
        func q(_ n: String) -> String? {
            // the server writes spaces as "+"
            c.percentEncodedQueryItems?.first { $0.name == n }?.value?
                .replacingOccurrences(of: "+", with: " ").removingPercentEncoding
        }
        guard let url = q("url"), !url.isEmpty, let token = q("token"), !token.isEmpty else { return nil }
        return Server(name: q("name") ?? "Server", url: url, token: token)
    }
}

/// Saved servers. Shared with the Share sheet extension through an App Group; if a re-signing tool
/// drops the group, the app and the extension each keep their own list.
final class Store: ObservableObject {
    private let defaults = Store.sharedDefaults
    @Published private(set) var servers: [Server] = []

    static var sharedDefaults: UserDefaults {
        let group = "group.com.crescendo.tailprint"
        if FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: group) != nil,
           let d = UserDefaults(suiteName: group) { return d }
        return .standard
    }

    init() { reload() }

    func reload() {
        if let data = defaults.data(forKey: "servers"),
           let list = try? JSONDecoder().decode([Server].self, from: data) { servers = list }
    }

    func add(_ s: Server) {
        servers.removeAll { $0.id == s.id }
        servers.append(s)
        save()
    }

    func remove(_ s: Server) {
        servers.removeAll { $0.id == s.id }
        save()
    }

    private func save() { defaults.set(try? JSONEncoder().encode(servers), forKey: "servers") }
}

struct PrintOptions {
    var printer = ""
    var copies = 1
    var duplex = ""      // "", "long", "short"
    var mono = false
    var paper = ""       // "", "a4", "letter", ...
    var pages = ""
    var orientation = ""
}

struct PrintFile: Identifiable {
    let id = UUID()
    let name: String
    let url: URL

    private static var folder: URL {
        let d = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try? FileManager.default.createDirectory(at: d, withIntermediateDirectories: true)
        return d
    }

    /// Takes a private copy, turning photo formats the server can't print (HEIC...) into JPEG.
    static func copy(of source: URL, name: String? = nil) throws -> PrintFile {
        let scoped = source.startAccessingSecurityScopedResource()
        defer { if scoped { source.stopAccessingSecurityScopedResource() } }
        let name = name ?? source.lastPathComponent
        let ext = (name as NSString).pathExtension.lowercased()
        if let type = UTType(filenameExtension: ext), type.conforms(to: .image),
           !["png", "jpg", "jpeg", "gif", "bmp", "tif", "tiff", "webp"].contains(ext) {
            return try image(Data(contentsOf: source), name: (name as NSString).deletingPathExtension)
        }
        let dest = folder.appendingPathComponent(name)
        try FileManager.default.copyItem(at: source, to: dest)
        return PrintFile(name: name, url: dest)
    }

    static func image(_ data: Data, name: String) throws -> PrintFile {
        guard let jpeg = UIImage(data: data)?.jpegData(compressionQuality: 0.92) else {
            throw APIError("Couldn't read that picture")
        }
        let dest = folder.appendingPathComponent(name + ".jpg")
        try jpeg.write(to: dest)
        return PrintFile(name: name + ".jpg", url: dest)
    }
}

struct APIError: LocalizedError {
    let message: String
    init(_ m: String) { message = m }
    var errorDescription: String? { message }
}

enum API {
    struct Printers: Decodable {
        let printers: [String]
        let `default`: String
    }

    private static func request(_ s: Server, _ path: String) throws -> URLRequest {
        guard let url = URL(string: s.base + path) else { throw APIError("That server address isn't valid") }
        var r = URLRequest(url: url)
        r.setValue(s.token, forHTTPHeaderField: "X-Token")
        return r
    }

    private static func check(_ data: Data, _ response: URLResponse) throws {
        let code = (response as? HTTPURLResponse)?.statusCode ?? 0
        if (200..<300).contains(code) { return }
        if code == 401 { throw APIError("Wrong token") }
        if code == 403 { throw APIError("The server refused this device (connect through Tailscale)") }
        let detail = (try? JSONSerialization.jsonObject(with: data) as? [String: Any])?["detail"] as? String
        throw APIError(detail ?? "HTTP \(code)")
    }

    static func printers(_ s: Server) async throws -> Printers {
        var r = try request(s, "/printers")
        r.timeoutInterval = 10
        let (data, response) = try await URLSession.shared.data(for: r)
        try check(data, response)
        return try JSONDecoder().decode(Printers.self, from: data)
    }

    /// Returns the server's warning when the job is queued but the printer has a problem.
    static func send(_ file: PrintFile, to s: Server, _ o: PrintOptions) async throws -> String? {
        let boundary = "tailprint-\(UUID().uuidString)"
        var body = Data()
        func add(_ text: String) { body.append(Data(text.utf8)) }
        for (k, v) in [("printer", o.printer), ("copies", String(o.copies)), ("duplex", o.duplex),
                       ("mono", o.mono ? "true" : "false"), ("paper", o.paper), ("pages", o.pages),
                       ("orientation", o.orientation)] {
            add("--\(boundary)\r\nContent-Disposition: form-data; name=\"\(k)\"\r\n\r\n\(v)\r\n")
        }
        let safe = file.name.replacingOccurrences(of: "\"", with: "_")
        add("--\(boundary)\r\nContent-Disposition: form-data; name=\"file\"; filename=\"\(safe)\"\r\n")
        add("Content-Type: application/octet-stream\r\n\r\n")
        body.append(try Data(contentsOf: file.url))
        add("\r\n--\(boundary)--\r\n")
        var r = try request(s, "/print")
        r.httpMethod = "POST"
        r.timeoutInterval = 300
        r.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        let (data, response) = try await URLSession.shared.upload(for: r, from: body)
        try check(data, response)
        return (try? JSONSerialization.jsonObject(with: data) as? [String: Any])?["warning"] as? String
    }
}
