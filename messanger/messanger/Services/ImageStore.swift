//
//  ImageStore.swift
//  messanger
//
//  Загружает изображения сообщений с Authorization и кэширует их в памяти.
//

import Foundation

actor ImageStore {
    private let api: APIClient
    private let cache = NSCache<NSNumber, NSData>()
    private var inFlight: [Int: Task<Data, Error>] = [:]
    private var generation = UUID()

    init(api: APIClient) {
        self.api = api
        cache.countLimit = 200
        cache.totalCostLimit = 128 * 1024 * 1024
    }

    func data(for messageID: Int) async throws -> Data {
        let generation = self.generation
        let key = NSNumber(value: messageID)
        if let cached = cache.object(forKey: key) {
            return cached as Data
        }

        if let task = inFlight[messageID] {
            return try await task.value
        }

        let task = Task { [api] in
            let data = try await api.imageData(messageID: messageID)
            try Task.checkCancellation()
            return data
        }
        inFlight[messageID] = task

        defer { if generation == self.generation { inFlight[messageID] = nil } }

        let data = try await task.value
        guard generation == self.generation else { throw CancellationError() }
        cache.setObject(data as NSData, forKey: key, cost: data.count)
        return data
    }

    func remove(messageID: Int) {
        inFlight.removeValue(forKey: messageID)?.cancel()
        cache.removeObject(forKey: NSNumber(value: messageID))
    }

    func reset() {
        generation = UUID()
        inFlight.values.forEach { $0.cancel() }
        inFlight = [:]
        cache.removeAllObjects()
    }
}
