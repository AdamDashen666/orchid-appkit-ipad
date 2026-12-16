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
    func findInBrowser(_ prefix:String) -> XCUIElement {
        return app.descendants(matching:.any).matching(NSPredicate(format:"label BEGINSWITH[c] %@",prefix)).firstMatch
    }
    func navigateToExample() {
        // On a newly booted device the first chooser may ignore directoryURL.
        for _ in 0..<6 {
            if findInBrowser("Distance").exists || findInBrowser("Field Notes").exists {return}
            let examples=findInBrowser("Examples")
            let folder=findInBrowser("Studio Files")
            if examples.exists && examples.isHittable {examples.tap()}
            else if folder.exists && folder.isHittable {folder.tap()}
            else {
                let location=findInBrowser("On My iPad")
                if location.exists && location.isHittable {location.tap()}
            }
            sleep(1)
        }
        print("FILES_NAVIGATION",app.debugDescription)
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
        navigateToExample()
        capture("Files-open")
        let items=app.descendants(matching:.any).matching(NSPredicate(format:"label BEGINSWITH %@", "Distance"))
        if !items.firstMatch.waitForExistence(timeout:10) { print("FILES_BROWSER",app.debugDescription);capture("Files-failure") }
        XCTAssertTrue(items.firstMatch.exists)
        items.firstMatch.tap()
        sleep(1)
        let open=app.buttons["Open"].firstMatch
        if open.waitForExistence(timeout:2) && open.isHittable { open.tap() }
        state("Copied")
        XCTAssertEqual(selection.label,"Import-01/Distance.swift")
        capture("Files-result")
        choice("folder","Files-preserve")
        cancel()
        XCTAssertEqual(selection.label,"Import-01/Distance.swift")
        print("FILES_COPY_AND_CANCEL_PASS")
        choice("folder","Files-project")
        navigateToExample()
        let dir=findInBrowser("Field Notes")
        XCTAssertTrue(dir.waitForExistence(timeout:12),app.debugDescription)
        dir.tap()
        sleep(1)
        capture("Files-folder-open")
        let confirm=app.buttons.matching(NSPredicate(format:"label == %@ OR label == %@", "Open","Choose")).firstMatch
        XCTAssertTrue(confirm.waitForExistence(timeout:8),app.debugDescription)
        confirm.tap()
        state("Copied")
        XCTAssertEqual(selection.label,"Import-02/main.swift")
        capture("Files-copied")
        print("FILES_FOLDER_COPY_PASS")
    }
}
