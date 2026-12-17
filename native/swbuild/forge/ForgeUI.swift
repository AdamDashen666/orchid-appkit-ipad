import XCTest

final class ForgeUI:XCTestCase {
    let app=XCUIApplication(bundleIdentifier:"org.localtest.orchidforge")
    func testCompiler() {
        continueAfterFailure=false
        app.launchArguments=["--orchid-audit"]
        app.launch()
        let status=app.staticTexts["status"].firstMatch
        let make=app.buttons["build"].firstMatch
        let editor=app.textViews["code"].firstMatch
        let console=app.textViews["console"].firstMatch
        XCTAssertTrue(make.waitForExistence(timeout:60))
        XCTAssertEqual(status.label,"准备就绪")
        for (index,action,source,wanted) in [(1,"original","func product","已导出 · Orchard-01.ipa"),
             (2,"invalid","#error","构建失败"),(3,"updated","&+ 3","已导出 · Orchard-02.ipa")] {
            let sample=app.buttons[action].firstMatch
            XCTAssertTrue(sample.isHittable)
            sample.tap()
            XCTAssertTrue((editor.value as? String)?.contains(source)==true)
            XCTAssertTrue(make.isHittable && make.isEnabled)
            make.tap()
            let done=NSPredicate(format:"label BEGINSWITH %@ OR label == %@","已导出","构建失败")
            let rc=XCTWaiter.wait(for:[XCTNSPredicateExpectation(predicate:done,object:status)],timeout:160)
            let shot=XCTAttachment(screenshot:XCUIScreen.main.screenshot())
            shot.name="Forge-\(index)"
            shot.lifetime = .keepAlways
            add(shot)
            let text=console.value as? String ?? ""
            print("FORGE_UI",index,status.label,text)
            XCTAssertEqual(rc,.completed)
            XCTAssertEqual(status.label,wanted)
            if index != 2 {
                for phase in ["Model","Views","Orchard"] {
                    XCTAssertTrue(text.contains("FORGE_PHASE \(phase) status=0"))
                }
                XCTAssertTrue(text.contains("aggregate succeeded"))
            } else {
                XCTAssertTrue(text.contains("Orchid test error"),text)
                XCTAssertTrue(text.contains("aggregate failed"))
            }
            print("FORGE_UI_PASS",index,action)
        }
        app.terminate()
    }
}
final class FirstChildUI:XCTestCase {
    func testFirst() {inspectApplication(self,42)}
}
final class SecondChildUI:XCTestCase {
    func testSecond() {inspectApplication(self,45)}
}
func inspectApplication(_ parent:XCTestCase,_ expected:Int) {
    let child=XCUIApplication(bundleIdentifier:"org.localtest.orchidchild")
    child.launch()
    let distance=child.staticTexts["distance"]
    XCTAssertTrue(distance.waitForExistence(timeout:32))
    XCTAssertEqual(distance.label,"\(expected) km")
    child.buttons["plus"].tap()
    XCTAssertEqual(distance.label,"\(expected+7) km")
    let shot=XCTAttachment(screenshot:XCUIScreen.main.screenshot())
    shot.name="Child-\(expected+7)"
    shot.lifetime = .keepAlways
    parent.add(shot)
    child.buttons["reset"].tap()
    XCTAssertEqual(distance.label,"\(expected) km")
    print("FORGE_CHILD_PASS",expected,expected+7,expected)
    child.terminate()
}
