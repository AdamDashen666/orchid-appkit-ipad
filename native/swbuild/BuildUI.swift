import XCTest

final class BuildUI:XCTestCase {
    func testSessions() {
        continueAfterFailure=false
        let app=XCUIApplication(bundleIdentifier:"org.localtest.orchidbuild")
        app.launch()
        let start=app.buttons["plan"].firstMatch
        let label=app.staticTexts["stage"].firstMatch
        XCTAssertTrue(start.waitForExistence(timeout:42),app.debugDescription)
        XCTAssertEqual(label.label,"准备就绪")
        for index in 1...2 {
            XCTAssertTrue(start.isEnabled && start.isHittable)
            start.tap()
            let condition=NSPredicate(format:"label BEGINSWITH %@ OR label CONTAINS %@","验证","写入失败")
            let response=XCTWaiter.wait(for:[XCTNSPredicateExpectation(predicate:condition,object:label)],timeout:90)
            let capture=XCTAttachment(screenshot:XCUIScreen.main.screenshot())
            capture.name="BuildRun-\(index)"
            capture.lifetime = .keepAlways
            add(capture)
            print("BUILD_REPORT",index,app.textViews["steps"].firstMatch.value ?? "missing")
            XCTAssertEqual(response,.completed)
            XCTAssertEqual(label.label,"验证通过 · \(index)",app.debugDescription)
            let content=app.textViews["steps"].firstMatch.value as? String ?? ""
            XCTAssertTrue(content.contains("SWB_PLAN_PASS sim in-process"))
            XCTAssertTrue(content.contains("SWB_CLOSURE sim "))
            print("SWB_VIEW_PASS",index)
        }
        app.terminate()
    }
}
