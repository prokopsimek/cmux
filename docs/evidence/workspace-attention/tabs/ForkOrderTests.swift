import Bonsplit
import XCTest

final class ForkOrderTests: XCTestCase {
    @MainActor
    func testReorderingInTheOtherPaneChangesSelectionAndManualOrder() throws {
        let c = BonsplitController()
        let firstPane = try XCTUnwrap(c.focusedPaneId)
        let left = try XCTUnwrap(c.createTab(title: "Build", inPane: firstPane))
        let right = Bonsplit.Tab(title: "Logs")
        let secondPane = try XCTUnwrap(c.splitPane(firstPane, orientation: .horizontal, withTab: right))
        let question = try XCTUnwrap(c.createTab(title: "Question", inPane: secondPane))
        c.selectTab(right.id)
        c.focusPane(firstPane)
        XCTAssertEqual(c.tabIds(inPane: secondPane), [right.id, question])
        XCTAssertEqual(c.selectedTabId(inPane: secondPane), right.id)
        XCTAssertEqual(c.focusedPaneId, firstPane)
        XCTAssertTrue(c.reorderTab(question, toIndex: 0))
        XCTAssertEqual(c.tabIds(inPane: secondPane), [question, right.id])
        XCTAssertEqual(c.selectedTabId(inPane: secondPane), question)
        XCTAssertEqual(c.focusedPaneId, secondPane)
        XCTAssertEqual(c.selectedTabId(inPane: firstPane), left)
    }
}
