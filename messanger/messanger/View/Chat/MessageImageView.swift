//
//  MessageImageView.swift
//  messanger
//

import SwiftUI
import Combine
import AppKit

struct MessageImageView: View {
    let message: Message
    let fallback: ImageAttachment
    let imageStore: ImageStore

    @State private var image: NSImage?
    @State private var isLoading = false
    @State private var didFail = false
    @State private var isPreviewPresented = false

    var body: some View {
        Group {
            if let image {
                Image(nsImage: image)
                    .resizable()
                    .aspectRatio(contentMode: .fit)
                    .frame(maxWidth: 320, maxHeight: 260)
                    .onTapGesture { isPreviewPresented = true }
                    .help("Open image")
            } else if didFail {
                VStack(spacing: 6) {
                    Image(systemName: "exclamationmark.triangle")
                        .font(.system(size: 18))
                        .foregroundStyle(.secondary)
                    Text(fallback.filename)
                        .font(.system(size: 9))
                        .foregroundStyle(.secondary)
                        .lineLimit(1)
                    Button("Retry") {
                        Task { await load(force: true) }
                    }
                    .buttonStyle(.borderless)
                    .font(.system(size: 10))
                }
                .frame(width: 200, height: 120)
                .background(Color.primary.opacity(0.05), in: RoundedRectangle(cornerRadius: 8))
            } else {
                ZStack {
                    Color.primary.opacity(0.05)
                    ProgressView()
                        .controlSize(.small)
                }
                .frame(width: 200, height: 130)
            }
        }
        .task(id: message.id) {
            await load(force: false)
        }
        .sheet(isPresented: $isPreviewPresented) {
            if let image {
                VStack(spacing: 12) {
                    HStack {
                        Text(fallback.filename).lineLimit(1)
                        Spacer()
                        Button("Close") { isPreviewPresented = false }
                            .keyboardShortcut(.cancelAction)
                    }
                    Image(nsImage: image).resizable().scaledToFit()
                        .frame(maxWidth: .infinity, maxHeight: .infinity)
                }
                .padding(16)
                .frame(minWidth: 600, idealWidth: 900, minHeight: 400, idealHeight: 700)
            }
        }
    }

    private func load(force: Bool) async {
        if image != nil && !force { return }
        if isLoading { return }

        isLoading = true
        didFail = false
        defer { isLoading = false }

        do {
            let data = try await imageStore.data(for: message.id)
            guard let decoded = NSImage(data: data) else {
                didFail = true
                return
            }
            image = decoded
        } catch {
            didFail = true
        }
    }
}
