//
//  AppConfig.swift
//  messanger
//
//  Production backend addresses. Environment variables can override them locally.
//

import Foundation

nonisolated enum AppConfig {
    private static let httpKey = "server.httpURL"
    private static let wsKey = "server.wsURL"

    static let defaultHTTPURL = URL(string: "https://api.nayx.eu")!
    static let defaultWSURL = URL(string: "wss://api.nayx.eu/ws")!

    static var httpBaseURL: URL {
        resolvedURL(
            environmentKey: "AIRMES_HTTP_URL",
            defaultsKey: httpKey,
            fallback: defaultHTTPURL
        )
    }

    static var webSocketURL: URL {
        resolvedURL(
            environmentKey: "AIRMES_WS_URL",
            defaultsKey: wsKey,
            fallback: defaultWSURL
        )
    }

    static var httpBaseURLString: String { httpBaseURL.absoluteString }

    /// Абсолютный URL для относительных путей из API (например, URL картинки).
    static func absoluteURL(path: String) -> URL? {
        if let url = URL(string: path), url.scheme != nil {
            return url
        }
        return URL(string: path, relativeTo: httpBaseURL)?.absoluteURL
    }

    static func setHTTPBaseURL(_ value: String) {
        UserDefaults.standard.set(value, forKey: httpKey)
    }

    static func setWebSocketURL(_ value: String) {
        UserDefaults.standard.set(value, forKey: wsKey)
    }

    static func resetServerURLs() {
        UserDefaults.standard.removeObject(forKey: httpKey)
        UserDefaults.standard.removeObject(forKey: wsKey)
    }

    private static func resolvedURL(
        environmentKey: String,
        defaultsKey: String,
        fallback: URL
    ) -> URL {
        if let raw = ProcessInfo.processInfo.environment[environmentKey],
           let url = URL(string: raw), url.scheme != nil {
            return url
        }
        if let raw = UserDefaults.standard.string(forKey: defaultsKey),
           let url = URL(string: raw), url.scheme != nil {
            return url
        }
        return fallback
    }
}

// MARK: - Notifications

extension Notification.Name {
    /// Приходит из APIClient при 401 на защищённом запросе.
    nonisolated static let apiUnauthorized = Notification.Name("AirMes.apiUnauthorized")
    /// Локальное завершение сессии: logout или истёкший токен.
    nonisolated static let sessionDidEnd = Notification.Name("AirMes.sessionDidEnd")
}
