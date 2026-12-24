import XCTest

/// Runs against a real TailPrint Time server on the build Mac (the simulator shares its localhost).
final class TailPrintUITests: XCTestCase {
    private func launch(_ extra: [String: String] = [:]) -> XCUIApplication {
        let app = XCUIApplication()
        app.launchEnvironment["TP_PAIR"] = ProcessInfo.processInfo.environment["TP_PAIR"] ?? ""
        for (k, v) in extra { app.launchEnvironment[k] = v }
        app.launch()
        return app
    }

    private func shot(_ name: String) {
        let a = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        a.name = name
        a.lifetime = .keepAlways
        add(a)
    }

    func test1Home() {
        let app = launch()
        let online = app.staticTexts.containing(NSPredicate(format: "label CONTAINS 'SmokePrinter'")).firstMatch
        XCTAssertTrue(online.waitForExistence(timeout: 30), "server not shown online")
        shot("home")
    }

    func test2PrintFromApp() {
        let app = launch(["TP_SAMPLE": "1"])
        let button = app.buttons["printButton"]
        XCTAssertTrue(button.waitForExistence(timeout: 30))
        let ready = expectation(for: NSPredicate(format: "isEnabled == true"), evaluatedWith: button)
        wait(for: [ready], timeout: 30)
        shot("print")
        button.tap()
        XCTAssertTrue(app.staticTexts.containing(NSPredicate(format: "label BEGINSWITH 'Sent to'"))
            .firstMatch.waitForExistence(timeout: 30))
    }

    func test3ShareSheet() {
        let app = launch(["TP_SHARE": "1"])
        let target = app.cells.matching(NSPredicate(format: "label == 'TailPrint Time'")).firstMatch
        let found = target.waitForExistence(timeout: 30)
        shot("sharesheet")
        XCTAssertTrue(found, "TailPrint Time missing from the Share sheet")
        target.tap()
        let button = app.buttons["printButton"]
        XCTAssertTrue(button.waitForExistence(timeout: 30), "extension did not open")
        let ready = expectation(for: NSPredicate(format: "isEnabled == true"), evaluatedWith: button)
        wait(for: [ready], timeout: 30)
        shot("extension")
        button.tap()
        sleep(5)
    }
}
