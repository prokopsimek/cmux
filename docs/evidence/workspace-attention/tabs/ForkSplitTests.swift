import AppKit
import SwiftUI
import Bonsplit
import XCTest

final class ForkSplitTests: XCTestCase {
    @MainActor
    func testIndependentPaneIndicators() throws {
        let workspace = FixtureWorkspace()
        let controller = workspace.bonsplitController
        let leftPane = try XCTUnwrap(controller.focusedPaneId)
        let left = try XCTUnwrap(controller.createTab(title: "Build", icon: "terminal", kind: "terminal"))
        let rightTab = Bonsplit.Tab(title: "Review", icon: "terminal", kind: "terminal")
        let rightPane = try XCTUnwrap(controller.splitPane(leftPane, orientation: .horizontal, withTab: rightTab))
        let leftPanel = UUID(), rightPanel = UUID()
        workspace.panels = [leftPanel: left, rightPanel: rightTab.id]
        controller.focusPane(leftPane)

        workspace.agentLifecycleStatesByPanelId = [leftPanel: ["codex": .running], rightPanel: ["claude": .running, "codex": .needsInput]]
        workspace.syncAgentStatusIndicatorsForAllPanels()
        let first = try XCTUnwrap(controller.tab(left)?.statusIndicator)
        let second = try XCTUnwrap(controller.tab(rightTab.id)?.statusIndicator)
        XCTAssertTrue(first.pulses)
        XCTAssertEqual(second.color, Color(nsColor: SidebarCompactStatusGlyph.needsInputColor))
        XCTAssertEqual(second.accessibilityLabel, "Needs input")
        XCTAssertFalse(second.pulses)
        XCTAssertEqual(controller.focusedPaneId, leftPane)

        let scene = BonsplitView(controller: controller) { tab, _ in
            Text(tab.title == "Build" ? "Building…" : "Approve the change?")
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        }.frame(width: 760, height: 160)
        let host = NSHostingView(rootView: scene)
        let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 760, height: 160),
                              styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: .aqua)
        window.contentView = host
        host.frame = NSRect(x: 0, y: 0, width: 760, height: 160)
        host.layoutSubtreeIfNeeded()
        // Offscreen AppKit split views install their pane hosts on the next layout pass.
        let deadline = Date(timeIntervalSinceNow: 3)
        var captured: NSBitmapImageRep?
        while Date() < deadline {
            RunLoop.main.run(until: Date(timeIntervalSinceNow: 0.04))
            host.layoutSubtreeIfNeeded()
            host.displayIfNeeded()
            let bitmap = try XCTUnwrap(host.bitmapImageRepForCachingDisplay(in: host.bounds))
            host.cacheDisplay(in: host.bounds, to: bitmap)
            if containsAmber(bitmap, rightHalf: true) {
                XCTAssertFalse(containsAmber(bitmap, rightHalf: false))
                captured = bitmap
                break
            }
        }
        let image = try XCTUnwrap(captured, "Expected an amber indicator in the right pane")
        let png = try XCTUnwrap(image.representation(using: .png, properties: [:]))
        let path = URL(fileURLWithPath: ProcessInfo.processInfo.environment["PROOF_PNG"]!)
        try png.write(to: path)

        controller.focusPane(rightPane)
        XCTAssertEqual(controller.tab(rightTab.id)?.statusIndicator, second)
        workspace.agentLifecycleStatesByPanelId[rightPanel] = ["codex": .backgroundWorkPending]
        workspace.syncAgentStatusIndicatorsForAllPanels()
        XCTAssertEqual(controller.tab(rightTab.id)?.statusIndicator?.symbolName, "hourglass")
        XCTAssertEqual(controller.tab(left)?.statusIndicator, first)
        workspace.agentLifecycleStatesByPanelId[rightPanel] = [:]
        workspace.syncAgentStatusIndicatorsForAllPanels()
        XCTAssertNil(controller.tab(rightTab.id)?.statusIndicator)
        XCTAssertEqual(controller.tab(left)?.statusIndicator, first)
    }
    private func containsAmber(_ image: NSBitmapImageRep, rightHalf: Bool) -> Bool {
        let half = image.pixelsWide / 2
        let start = rightHalf ? half : 0
        for x in stride(from: start, to: start + half, by: 2) {
            for y in stride(from: 0, to: image.pixelsHigh, by: 2) {
                guard let pixel = image.colorAt(x: x, y: y)?.usingColorSpace(.sRGB) else { continue }
                if pixel.redComponent > 0.82, (0.45...0.88).contains(pixel.greenComponent),
                   pixel.blueComponent < 0.45 { return true }
            }
        }
        return false
    }

}
