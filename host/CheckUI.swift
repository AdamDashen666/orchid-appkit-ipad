import XCTest
final class CheckUI: XCTestCase {
    func testControlAndPair() {
        continueAfterFailure=false
        for negative in [true,false] {
            let app=XCUIApplication(bundleIdentifier:"org.localtest.orchidcheck"+(negative ? ".missing" : ""))
            app.launch()
            let tap=app.buttons["touch"]
            XCTAssertTrue(tap.waitForExistence(timeout:20),app.debugDescription)
            XCTAssertTrue(app.staticTexts["OrchidOne"].label.contains("已执行"))
            let expected=negative ? "文件缺失":"已执行"
            XCTAssertTrue(app.staticTexts["OrchidTwo"].label.contains(expected))
            for i in 1...3 {
                tap.tap()
                XCTAssertEqual(tap.value as? String,String(i))
            }
            let pic=XCTAttachment(screenshot:XCUIScreen.main.screenshot())
            pic.name=negative ? "Witness-omitted" : "Witness-loaded"
            pic.lifetime = .keepAlways
            add(pic)
            print("LOCAL_CHECK_INTERACTION",negative ? "missing" : "pair",3)
            app.terminate()
        }
    }
}
