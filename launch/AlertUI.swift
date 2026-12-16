import XCTest
final class AlertUI: XCTestCase {
    func testCancelAndOpen() {
        continueAfterFailure=false
        let app=XCUIApplication(bundleIdentifier:"org.localtest.macprobe.sheet")
        app.launch()
        let button=app.buttons["sheet-open"]
        let result=app.staticTexts["sheet-result"]
        let editor=app.textViews["source"]
        XCTAssertTrue(button.waitForExistence(timeout:12))
        XCTAssertEqual(result.label,"No document")
        func ask(_ reply:String, _ name:String) {
            button.tap()
            let sheet=app.alerts.firstMatch
            XCTAssertTrue(sheet.waitForExistence(timeout:8))
            XCTAssertTrue(sheet.staticTexts["Open Distance.swift?"].exists)
            XCTAssertTrue(sheet.buttons["Open sample"].exists && sheet.buttons["Keep current"].exists)
            let screenshot=XCTAttachment(screenshot:XCUIScreen.main.screenshot())
            screenshot.name=name
            screenshot.lifetime = .keepAlways
            add(screenshot)
            sheet.buttons[reply].tap()
            let gone=XCTNSPredicateExpectation(predicate:NSPredicate(format:"exists == false"),object:sheet)
            XCTAssertEqual(XCTWaiter.wait(for:[gone],timeout:6),.completed)
        }
        ask("Keep current","Cancel-control")
        XCTAssertEqual(result.label,"Kept current file")
        XCTAssertFalse((editor.value as? String ?? "").contains("6 * 7"))
        ask("Open sample","Open-control")
        XCTAssertEqual(result.label,"Distance.swift  ·  3 lines")
        XCTAssertTrue((editor.value as? String ?? "").contains("6 * 7"))
        let final=XCTAttachment(screenshot:XCUIScreen.main.screenshot())
        final.name="Sheet-result"
        final.lifetime = .keepAlways
        add(final)
        ask("Keep current","Preserve-control")
        XCTAssertEqual(result.label,"Kept current file")
        XCTAssertTrue((editor.value as? String ?? "").contains("6 * 7"))
        print("ALERT_TOUCH_PASS 1001 1000 1001")
    }
}
