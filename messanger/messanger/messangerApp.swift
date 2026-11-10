//
//  messangerApp.swift
//  messanger
//
//  Created by Andrei Smetanin on 19.10.2026.
//

import SwiftUI

@main
struct messangerApp: App {
    var body: some Scene {
        WindowGroup {
            ContentView()
        }
        
        // Hiding Title Bar...
        .windowStyle(HiddenTitleBarWindowStyle())
    }
}

// Hiding Textfiels Focus Ring...
extension NSTextField {
    open override var focusRingType: NSFocusRingType {
        
        get{.none}
        set{}
    }
}
