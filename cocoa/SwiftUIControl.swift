import XCTest
final class BrowserUI: XCTestCase {
    func testSearchAndSelect() {
        continueAfterFailure=false
        let app=XCUIApplication(bundleIdentifier:"org.localtest.macprobe.swift")
        app.launch()
        let source=app.textViews["source"]
        XCTAssertTrue(source.waitForExistence(timeout:12),app.debugDescription)
        XCTAssertTrue((source.value as? String)?.contains("walks.reduce")==true)
        app.buttons["Drink.swift"].tap()
        XCTAssertTrue((source.value as? String)?.contains("struct Drink")==true)
        let field=app.descendants(matching:.any)["search"]
        XCTAssertTrue(field.exists,app.debugDescription)
        field.tap()
        field.typeText("summ")
        let correct=app.staticTexts["Summary.swift"]
        XCTAssertTrue(correct.waitForExistence(timeout:4),app.debugDescription)
        XCTAssertTrue((source.value as? String)?.contains("describe(42)")==true)
        let attachment=XCTAttachment(screenshot:XCUIScreen.main.screenshot())
        attachment.name="Search"
        attachment.lifetime = .keepAlways
        add(attachment)
        print("SWIFT_TOUCH_PASS Routes Drink Summary")
    }
}
