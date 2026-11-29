//
//  ComposerView.swift
//  messanger
//

import SwiftUI
import Combine

struct ComposerView: View {
    @ObservedObject var chat: ChatStore
    var onAttach: () -> Void

    @FocusState private var isFocused: Bool

    var body: some View {
        HStack(spacing: 10) {
            Button(action: onAttach) {
                Image(systemName: "paperclip")
                    .font(.system(size: 15, weight: .medium))
                    .foregroundStyle(.secondary)
            }
            .buttonStyle(.plain)
            .disabled(chat.isUploading || chat.isSending)
            .keyboardShortcut("i", modifiers: [.command, .shift])
            .help("Choose a JPEG, PNG, or WebP image up to 5 MiB (⇧⌘I)")
            .accessibilityLabel("Attach image")
            .accessibilityIdentifier("attachImageButton")

            TextField("Type a message", text: $chat.draft, axis: .vertical)
                .lineLimit(1...5)
                .textFieldStyle(.plain)
                .focused($isFocused)
                .padding(.vertical, 7)
                .padding(.horizontal, 12)
                .background(
                    Capsule()
                        .fill(Color.primary.opacity(0.06))
                )
                .overlay {
                    Capsule()
                        .stroke(Color.primary.opacity(0.08), lineWidth: 1)
                }
                .onKeyPress(keys: [.return], phases: .down) { event in
                    if event.modifiers.contains(.shift) { return .ignored }
                    Task { await chat.send() }
                    return .handled
                }
                .onChange(of: chat.draft) { chat.draftChanged() }

            if chat.isSending || chat.isUploading {
                ProgressView()
                    .controlSize(.small)
            } else {
                Button {
                    Task { await chat.send() }
                } label: {
                    Image(systemName: "paperplane.fill")
                        .font(.system(size: 15, weight: .semibold))
                        .foregroundStyle(chat.canSend ? Color.accentColor : Color.secondary)
                }
                .buttonStyle(.plain)
                .disabled(!chat.canSend)
                .help("Send")
                .accessibilityLabel("Send")
                .accessibilityIdentifier("sendMessageButton")
            }
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 10)
    }
}
