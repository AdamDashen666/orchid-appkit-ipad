import XCTest

final class ProbeUI: XCTestCase {
    func testThreeTaps() {
        continueAfterFailure=false
        let app=XCUIApplication(bundleIdentifier:"org.localtest.macprobe")
        app.launch()
        XCTAssertTrue(app.wait(for:.runningForeground,timeout:20))
        let window=app.windows.firstMatch
        XCTAssertTrue(window.waitForExistence(timeout:12))
        for i in 1...3 {
            XCTAssertTrue(window.isHittable)
            window.coordinate(withNormalizedOffset:CGVector(dx:0.45,dy:0.45)).tap()
            XCTAssertEqual(app.state,.runningForeground)
            print("PROBE_TOUCH_SENT",i)
        }
        let image=XCTAttachment(screenshot:XCUIScreen.main.screenshot())
        image.name="MacProbe-Three-Taps"
        image.lifetime = .keepAlways
        add(image)
    }
}
