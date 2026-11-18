import Foundation

nonisolated struct ImageUploadDraft: Identifiable, Sendable {
    let id = UUID()
    let data: Data
    let contentType: String
    let filename: String

    init(data: Data, filename: String) throws {
        self.contentType = try ImageUpload.contentType(for: data)
        self.data = data
        self.filename = filename
    }

    var sizeDescription: String {
        if data.count >= 1024 * 1024 {
            return String(format: "%.1f MiB", Double(data.count) / (1024 * 1024))
        }
        if data.count >= 1024 {
            return String(format: "%.1f KiB", Double(data.count) / 1024)
        }
        return "\(data.count) bytes"
    }
}

nonisolated enum ImageUpload {
    static let maximumBytes = 5 * 1024 * 1024

    /// Detect the actual format rather than trusting a filename extension.
    static func contentType(for data: Data) throws -> String {
        guard data.count <= maximumBytes else { throw APIError.payloadTooLarge }
        if data.starts(with: [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]) {
            return "image/png"
        }
        if data.starts(with: [0xFF, 0xD8, 0xFF]) { return "image/jpeg" }
        if data.count >= 12, data.starts(with: Data("RIFF".utf8)),
           data.subdata(in: 8..<12) == Data("WEBP".utf8) {
            return "image/webp"
        }
        throw APIError.badRequest("Only JPEG, PNG, and WebP images are supported.")
    }

    /// Optional display metadata must be a safe ASCII header value.
    static func headerFilename(_ filename: String?) -> String? {
        guard let filename else { return nil }
        let basename = (filename as NSString).lastPathComponent
        guard !basename.isEmpty, basename.utf8.count <= 200,
              basename.unicodeScalars.allSatisfy({ (32...126).contains(Int($0.value)) }) else {
            return nil
        }
        return basename
    }
}
