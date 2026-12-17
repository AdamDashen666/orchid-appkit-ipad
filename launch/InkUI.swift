import XCTest

final class InkUI: XCTestCase {
    func testTwoPathsAndIsolation() {
        continueAfterFailure = false
        let app = XCUIApplication(bundleIdentifier: "org.localtest.orchidink")
        app.launch()
        let distance = app.staticTexts["ink.distance"]
        let more = app.buttons["ink.more"], reset = app.buttons["ink.reset"]
        func confirm(_ amount: String, _ shot: String) {
            XCTAssertTrue(distance.waitForExistence(timeout: 25))
            let wanted = NSPredicate(format: "label == %@", amount + " km")
            let ready = XCTNSPredicateExpectation(predicate: wanted, object: distance)
            XCTAssertEqual(XCTWaiter.wait(for: [ready], timeout: 12), .completed)
            XCTAssertEqual(more.isEnabled, amount == "42")
            XCTAssertEqual(reset.isEnabled, amount == "49")
            XCTAssertTrue(app.staticTexts["ink.result"].label.contains("粘贴板读写均通过"))
            let snap = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
            snap.name = shot
            snap.lifetime = .keepAlways
            add(snap)
            print("INK_UI_PASS", amount, shot)
        }
        confirm("42","Ink-start")
        more.tap()
        confirm("49","Ink-advance")
        reset.tap()
        confirm("42","Ink-reset")
    }
}
