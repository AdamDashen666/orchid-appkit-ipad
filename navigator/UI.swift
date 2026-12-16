import XCTest
final class OutlineUI: XCTestCase {
    func testOutlineInBothOrientations() {
        #if ORCHID_BINDINGS
        let app = XCUIApplication(bundleIdentifier:"org.localtest.macprobe.bindings")
        #elseif ORCHID_RICH
        let app = XCUIApplication(bundleIdentifier:"org.localtest.macprobe.rich")
        #else
        let app = XCUIApplication(bundleIdentifier:"org.localtest.macprobe.navigator")
        #endif
        continueAfterFailure=false
        app.launch()
        func row(_ value:String) -> XCUIElement {app.cells[value].firstMatch}
        func expectText(_ value:String) {
            let code=app.textViews["source"]
            XCTAssertTrue(code.waitForExistence(timeout:10))
            let p=NSPredicate(format:"value CONTAINS %@", value)
            let match=XCTNSPredicateExpectation(predicate:p,object:code)
            XCTAssertEqual(XCTWaiter.wait(for:[match],timeout:8),.completed)
        }
        func save(_ name:String) {
            // Element rectangles can crop a portrait pixel buffer during a landscape test.
            let png=XCTAttachment(screenshot:XCUIScreen.main.screenshot())
            png.name=name
            png.lifetime = .keepAlways
            add(png)
        }
        XCTAssertTrue(row("Water.swift").waitForExistence(timeout:10))
        expectText("let milliliters = 250")
        save("Portrait")
        let screen=app.frame
        XCTAssertGreaterThan(screen.height,screen.width)
        let source=app.textViews["source"]
        XCTAssertGreaterThan(source.frame.height,screen.height*0.69)
        XCTAssertFalse(row("Excluded.swift").exists)
        #if ORCHID_BINDINGS
        let reset=app.buttons["filter-reset"]
        let count=app.staticTexts["filter-status"]
        let filters=app.segmentedControls.firstMatch
        XCTAssertTrue(filters.waitForExistence(timeout:5))
        XCTAssertTrue(count.label.contains("4 个文件"))
        XCTAssertFalse(reset.isEnabled)
        filters.buttons["Swift"].tap()
        XCTAssertTrue(reset.isEnabled)
        XCTAssertTrue(count.label.contains("Swift") && count.label.contains("2 个文件"))
        XCTAssertFalse(row("Controls.m").exists)
        XCTAssertTrue(row("Canvas.swift").exists)
        row("Canvas.swift").tap()
        expectText("enum Slot: Int32")
        filters.buttons["C / ObjC"].tap()
        XCTAssertFalse(row("Canvas.swift").exists)
        XCTAssertTrue(row("Controls.m").exists && row("Progress.c").exists)
        expectText("UIApplicationMain")
        save("Filtered")
        reset.tap()
        XCTAssertFalse(reset.isEnabled)
        XCTAssertTrue(count.label.contains("4 个文件"))
        expectText("let milliliters = 250")
        print("BINDING_INTERACTION_PASS 4 2 2 4 disabled enabled disabled")
        #endif
        #if ORCHID_RICH
        app.buttons["locate"].tap()
        XCTAssertTrue(app.staticTexts["change-status"].label.contains("250 mL"))
        app.buttons["update"].tap()
        expectText("let milliliters = 375")
        XCTAssertTrue(app.staticTexts["change-status"].label.contains("375 mL"))
        app.buttons["undo"].tap()
        expectText("let milliliters = 250")
        app.buttons["redo"].tap()
        expectText("let milliliters = 375")
        save("Rich-Edit")
        #endif
        row("Support").tap()
        XCTAssertFalse(row("Canvas.swift").exists)
        row("Support").tap()
        row("Canvas.swift").tap()
        expectText("enum Slot: Int32")
        row("Sources").tap()
        XCTAssertFalse(row("Water.swift").exists)
        row("Sources").tap()
        row("Progress.c").tap()
        expectText("pulse_percent")
        XCUIDevice.shared.orientation = .landscapeLeft
        let landscape=XCTNSPredicateExpectation(predicate:NSPredicate { _,_ in
            let bounds=app.frame
            return bounds.width>bounds.height && source.frame.width>bounds.width*0.60
        },object:app)
        XCTAssertEqual(XCTWaiter.wait(for:[landscape],timeout:15),.completed)
        row("Controls.m").tap()
        expectText("UIApplicationMain")
        save("Controls")
        print("NAV_ROTATION_PASS",screen,app.frame,source.frame)
        row("Water.swift").tap()
        #if ORCHID_RICH
        expectText("let milliliters = 375")
        app.buttons["undo"].tap()
        print("RICH_CONTROL_PASS 250 375 250 375 returned 375 undo")
        #endif
        expectText("let milliliters = 250")
        print("NAV_INTERACTION_PASS Water Support Canvas Sources Progress Controls Water")
    }
}
