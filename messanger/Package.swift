// swift-tools-version: 6.0
import PackageDescription

// Tests the same core files compiled by the Xcode app, without UI/signing.
let package = Package(
    name: "MessengerCore",
    platforms: [.macOS("26.0")],
    targets: [
        .target(
            name: "MessengerCore",
            path: "messanger",
            exclude: [
                "Assets.xcassets", "View", "ViewModel",
                "ContentView.swift", "messangerApp.swift", "App/AppEnvironment.swift"
            ]
        ),
        .testTarget(name: "MessengerCoreTests", dependencies: ["MessengerCore"], path: "Tests")
    ],
    swiftLanguageModes: [.v5]
)
