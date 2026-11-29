//
//  messangerApp.swift
//  messanger
//
//  Created by Andrei Smetanin on 19.10.2026.
//

import SwiftUI
import Combine

@main
struct messangerApp: App {
    @StateObject private var environment = AppEnvironment()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(environment)
                .frame(minWidth: 900, minHeight: 600)
        }
        // Стартовый размер окна остается прежним (screen.width / 1.2, screen.height - 60),но теперь вёрстка подстраивается под любой размер, включая полноэкранный режим.
        .defaultSize(width: Self.defaultWindowSize.width, height: Self.defaultWindowSize.height)
        .windowResizability(.contentMinSize)

        // Hiding Title Bar...
        .windowStyle(HiddenTitleBarWindowStyle())
    }

    private static var defaultWindowSize: CGSize {
        guard let visibleFrame = NSScreen.main?.visibleFrame else {
            return CGSize(width: 1200, height: 800)
        }
        return CGSize(width: visibleFrame.width / 1.2, height: visibleFrame.height - 60)
    }
}

// Hiding Textfiels Focus Ring...
extension NSTextField {
    open override var focusRingType: NSFocusRingType {

        get{.none}
        set{}
    }
}
