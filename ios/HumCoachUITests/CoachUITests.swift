import XCTest

final class CoachUITests: XCTestCase {
    func testDemoAdvancesThroughPauseAndKeepsHistoryEmpty() {
        let app = XCUIApplication()
        app.launch()
        let instruction = app.staticTexts["coach-instruction"]
        XCTAssertTrue(instruction.waitForExistence(timeout: 10))
        XCTAssertEqual(instruction.label, "Two-minute timer")
        XCTAssertLessThan(app.staticTexts["Upper left"].frame.midX, app.staticTexts["Upper right"].frame.midX)
        XCTAssertLessThan(app.staticTexts["Lower left"].frame.midX, app.staticTexts["Lower right"].frame.midX)

        let demo = app.buttons["try-demo"]
        XCTAssertTrue(demo.exists)
        if !demo.isHittable { app.swipeUp() }
        demo.tap()
        assertLabel("Brush your upper right", on: instruction, timeout: 3)
        assertLabel("Paused", on: instruction, timeout: 9)
        assertLabel("Demo complete", on: instruction, timeout: 20)

        app.buttons["history-button"].tap()
        XCTAssertTrue(app.staticTexts["history-empty"].waitForExistence(timeout: 5))
    }

    private func assertLabel(_ label: String, on element: XCUIElement, timeout: TimeInterval) {
        let matches = XCTNSPredicateExpectation(predicate: NSPredicate(format: "label == %@", label), object: element)
        XCTAssertEqual(XCTWaiter.wait(for: [matches], timeout: timeout), .completed)
    }
}
