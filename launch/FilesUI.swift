import XCTest

final class FilesUI: XCTestCase {
    let app = XCUIApplication(bundleIdentifier:"org.localtest.macprobe.files")
    func capture(_ title:String) {
        let pic=XCTAttachment(screenshot:XCUIScreen.main.screenshot())
        pic.name=title
        pic.lifetime = .keepAlways
        add(pic)
    }
    func state(_ label:String) {
        let status=app.staticTexts["import-state"].firstMatch
        let result=XCTWaiter.wait(for:[XCTNSPredicateExpectation(predicate:NSPredicate(format:"label == %@",label),object:status)],timeout:16)
        if result != .completed { capture("Files-failure");print(app.debugDescription) }
        XCTAssertEqual(result,.completed)
        print("FILES_STATE",label)
    }
    func choice(_ role:String, _ pic:String) {
        app.buttons[role].tap()
        let cancel=app.buttons["Cancel"].firstMatch
        let found=cancel.waitForExistence(timeout:15)
        sleep(1)
        capture(pic)
        if !found {print(app.debugDescription)}
        XCTAssertTrue(found)
    }
    func cancel() {
        app.buttons["Cancel"].firstMatch.tap()
        state("Cancelled")
    }
    func testFiles() {
        continueAfterFailure=false
        app.launchArguments=["--orchid-file-fixture"]
        app.launch()
        state("Ready")
        let selection=app.staticTexts["import-result"].firstMatch
        choice("file","Files-file")
        cancel()
        XCTAssertEqual(selection.label,"No selection")
        choice("folder","Files-folder")
        cancel()
        XCTAssertEqual(selection.label,"No selection")
        print("FILES_CANCEL_PASS")
        choice("file","Files-select")
        let items=app.descendants(matching:.any).matching(NSPredicate(format:"label BEGINSWITH %@", "Distance"))
        if !items.firstMatch.waitForExistence(timeout:10) { print("FILES_BROWSER",app.debugDescription);capture("Files-failure") }
        XCTAssertTrue(items.firstMatch.exists)
        items.firstMatch.tap()
        let open=app.buttons["Open"].firstMatch
        if open.waitForExistence(timeout:2) && open.isHittable { open.tap() }
        state("Copied")
        XCTAssertEqual(selection.label,"Import-01/Distance.swift")
        capture("Files-result")
        choice("folder","Files-preserve")
        cancel()
        XCTAssertEqual(selection.label,"Import-01/Distance.swift")
        print("FILES_COPY_AND_CANCEL_PASS")
    }
}
