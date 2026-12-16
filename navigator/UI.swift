import XCTest
final class OutlineUI: XCTestCase {
    func testOutlineInBothOrientations() {
        let app = XCUIApplication(bundleIdentifier:"org.localtest.macprobe.navigator")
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
        expectText("let milliliters = 250")
        print("NAV_INTERACTION_PASS Water Support Canvas Sources Progress Controls Water")
    }
}
