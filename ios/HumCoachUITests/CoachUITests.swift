import XCTest

final class CoachUITests: XCTestCase {
    func testAddTwoPeopleAndFilterHistoryWithoutConnecting() {
        let app = XCUIApplication()
        app.launch()
        XCTAssertTrue(app.buttons["family-button"].waitForExistence(timeout: 10))
        app.buttons["history-button"].tap()
        app.buttons["history-family-button"].tap()

        let suffix = UUID().uuidString.prefix(6)
        let names = ["Rowan \(suffix)", "Avery \(suffix)"]
        let nameField = app.textFields["family-add-name"]
        for name in names {
            nameField.tap()
            nameField.typeText(name + "\n")
            XCTAssertTrue(app.buttons[name].waitForExistence(timeout: 5))
        }

        app.navigationBars["Family"].buttons.element(boundBy: 0).tap()
        let filter = app.buttons["history-person-filter"]
        let empty = app.staticTexts["history-empty"]
        for option in names + ["Unassigned", "All"] {
            filter.tap()
            app.buttons[option].tap()
            let expected: String
            switch option {
            case "Unassigned": expected = "No unassigned brushings"
            case "All": expected = "No completed brushings yet"
            default: expected = "No brushings for \(option)"
            }
            assertLabel(expected, on: empty, timeout: 5)
        }
    }

    func testDemoAdvancesThroughPauseAndKeepsHistoryEmpty() {
        let app = XCUIApplication()
        app.launch()
        let timerStyle = app.segmentedControls["coach-style-picker"].buttons["Timer"]
        XCTAssertTrue(timerStyle.waitForExistence(timeout: 10))
        if !timerStyle.isSelected { timerStyle.tap() }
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

    func testGardenPausesGrowthAndCompletesWithoutSavingPractice() {
        let app = XCUIApplication()
        app.launch()
        let garden = app.segmentedControls["coach-style-picker"].buttons["Garden"]
        XCTAssertTrue(garden.waitForExistence(timeout: 10))
        if !garden.isSelected { garden.tap() }
        let upperRight = app.staticTexts["garden-cell-0"]
        let upperLeft = app.staticTexts["garden-cell-1"]
        XCTAssertTrue(upperRight.waitForExistence(timeout: 5))
        XCTAssertLessThan(upperLeft.frame.midX, upperRight.frame.midX)

        let demo = app.buttons["try-demo"]
        let scrolledToDemo = !demo.isHittable
        if scrolledToDemo { app.swipeUp() }
        demo.tap()
        if scrolledToDemo { app.swipeDown() }
        let instruction = app.staticTexts["coach-instruction"]
        assertLabel("Paused", on: instruction, timeout: 10)
        XCTAssertEqual(upperRight.value as? String, "In bloom, 30 of 30 seconds")
        XCTAssertTrue((upperLeft.value as? String)?.hasPrefix("Paused here, ") == true)
        let attachment = XCTAttachment(screenshot: app.screenshot())
        attachment.name = "Garden paused during practice"
        attachment.lifetime = .keepAlways
        add(attachment)
        assertLabel("Demo complete", on: instruction, timeout: 20)
        for area in 0..<4 {
            XCTAssertEqual(app.staticTexts["garden-cell-\(area)"].value as? String, "In bloom, 30 of 30 seconds")
        }
        app.buttons["history-button"].tap()
        XCTAssertTrue(app.staticTexts["history-empty"].waitForExistence(timeout: 5))
    }

    func testSurfacesPracticeKeepsItsPromptThroughPause() {
        let app = XCUIApplication()
        app.launch()
        let surfaces = app.segmentedControls["coach-style-picker"].buttons["Surfaces"]
        XCTAssertTrue(surfaces.waitForExistence(timeout: 10))
        if !surfaces.isSelected { surfaces.tap() }
        let instruction = app.staticTexts["coach-instruction"]
        XCTAssertEqual(instruction.label, "Two-minute surface coach")

        let demo = app.buttons["try-demo"]
        if !demo.isHittable { app.swipeUp() }
        demo.tap()
        let progress = app.staticTexts["coach-surface-progress"]
        XCTAssertTrue(progress.waitForExistence(timeout: 5))
        assertLabel("Paused", on: instruction, timeout: 10)
        XCTAssertEqual(progress.label, "Surface 6 of 16")
        XCTAssertTrue(app.staticTexts["Upper front teeth, inside"].exists)
        let attachment = XCTAttachment(screenshot: app.screenshot())
        attachment.name = "Surface prompt during practice pause"
        attachment.lifetime = .keepAlways
        add(attachment)

        assertLabel("Demo complete", on: instruction, timeout: 20)
        app.buttons["history-button"].tap()
        XCTAssertTrue(app.staticTexts["history-empty"].waitForExistence(timeout: 5))
    }

    private func assertLabel(_ label: String, on element: XCUIElement, timeout: TimeInterval) {
        let matches = XCTNSPredicateExpectation(predicate: NSPredicate(format: "label == %@", label), object: element)
        XCTAssertEqual(XCTWaiter.wait(for: [matches], timeout: timeout), .completed)
    }
}

#if HUM_SUMMARY_FIXTURE && targetEnvironment(simulator)
// tools/verify_recovered_summary.py supplies the saved report in a new simulator.
final class RecoveredSummaryTests: XCTestCase {
    func testVisibleSelectionSummary() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchArguments += ["-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
        app.launch()

        func tap(_ button: XCUIElement) {
            XCTAssertTrue(button.waitForExistence(timeout: 10))
            button.tap()
        }
        tap(app.buttons["history-button"])
        tap(app.buttons["recovered-history-link"])
        tap(app.buttons.matching(NSPredicate(format: "label CONTAINS %@", "Synthetic summary.jsonl")).firstMatch)

        func expect(_ id: String, _ value: String) {
            let row = app.descendants(matching: .any).matching(identifier: id).firstMatch
            let matches = NSPredicate { candidate, _ in
                guard let element = candidate as? XCUIElement, element.exists else { return false }
                let text = [element.label, element.value as? String ?? ""].joined(separator: " ")
                return text.split(separator: ",").contains { $0.trimmingCharacters(in: .whitespaces) == value }
            }
            let ready = XCTNSPredicateExpectation(predicate: matches, object: row)
            XCTAssertEqual(XCTWaiter.wait(for: [ready], timeout: 5), .completed, "\(id) expected \(value)")
            XCTAssertFalse(row.frame.isEmpty)
            XCTAssertTrue(app.frame.intersects(row.frame))
        }

        let filter = app.buttons["recovered-history-person-filter"]
        for (person, count, dates, measured) in [
            ("Aspen", "2", "2026-01-01 to 2026-01-03", "1"),
            ("Birch", "1", "2026-01-15", "1"),
            ("Cedar", "1", "Unavailable", "0"),
            ("Maple", "1", "2026-02-01", "0"),
            ("Unassigned", "1", "2026-01-07", "1"),
            ("All", "6", "2026-01-01 to 2026-02-01", "3")
        ] {
            tap(filter)
            tap(app.buttons[person])
            expect("recovered-history-session-count", count)
            expect("recovered-history-date-range", dates)
            expect("recovered-history-surface-session-count", measured)
        }
    }
}
#endif
