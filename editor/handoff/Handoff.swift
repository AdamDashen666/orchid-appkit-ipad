    func testCopyEditBuild() {
        continueAfterFailure=false
        let owner=XCUIApplication(bundleIdentifier:"org.localtest.orchidorigin")
        owner.launch()
        let seed=owner.staticTexts["seed"].firstMatch
        XCTAssertTrue(seed.waitForExistence(timeout:35),owner.debugDescription)
        XCTAssertTrue(seed.label.contains("Orchard.xcodeproj"),seed.label)
        capture("Owner")
        if ProcessInfo.processInfo.operatingSystemVersion.majorVersion >= 27 {saveCopies(owner)}
        owner.terminate()
        app.launch()
        let editor=app.textViews["source"].firstMatch
        XCTAssertTrue(editor.waitForExistence(timeout:40),app.debugDescription)
        let title=app.staticTexts["file"].firstMatch
        func openBrowser(_ name:String) {
            menu("open",name)
            let cancel=app.buttons["Cancel"].firstMatch
            let ready=cancel.waitForExistence(timeout:100)
            if !ready {capture("No-browser");print(app.debugDescription)}
            XCTAssertTrue(ready)
            sleep(1)
        }
        openBrowser("导入单个文件")
        navigateToExample()
        let code=findInBrowser("DailyMeasure")
        capture("Source-browser")
        XCTAssertTrue(code.waitForExistence(timeout:18),app.debugDescription)
        selectItem(code)
        sleep(1)
        let open=app.buttons["Open"].firstMatch
        if open.waitForExistence(timeout:3) && open.isHittable && open.isEnabled {open.tap()}
        expect("已导入副本 · Import-01",timeout:42)
        XCTAssertEqual(title.label,"DailyMeasure.swift")
        XCTAssertEqual(editor.value as? String,"print(6 * 7)\n")
        capture("Source-opened")
        tap("run")
        expect("运行完成",timeout:178)
        output("42")
        func closeOutput() {
            let button=app.buttons["dismiss"].firstMatch
            XCTAssertTrue(button.waitForExistence(timeout:8) && button.isHittable)
            let height=editor.frame.height
            func collapsed()->Bool {
                if !button.exists {return true}
                return !button.isHittable && editor.frame.height>height+25
            }
            button.tap()
            for _ in 0..<6 {
                sleep(1)
                if collapsed() {return}
            }
            capture("Output-state")
            print("OUTPUT_STATE",height,editor.frame,button.frame)
            if button.exists && button.isHittable && editor.frame.height<=height+2 {
                button.coordinate(withNormalizedOffset:CGVector(dx:0.45,dy:0.48)).tap()
                for _ in 0..<6 {
                    sleep(1)
                    if collapsed() {return}
                }
            }
            XCTAssertTrue(collapsed(),app.debugDescription)
        }
        closeOutput()
        capture("Before-edit")
        menu("tools","全选代码")
        expect("已全选")
        editor.typeText("print(7 * 8)")
        tap("save")
        expect("已保存")
        tap("run")
        expect("运行完成",timeout:178)
        output("56")
        capture("Source-edited")
        print("HANDOFF_COPY_EDIT_PASS 42 56")
        closeOutput()
        openBrowser("导入工程文件夹")
        navigateToExample()
        let folder=findInBrowser("Field Notes")
        XCTAssertTrue(folder.waitForExistence(timeout:15),app.debugDescription)
        selectItem(folder)
        sleep(1)
        capture("Project-browser")
        let confirm=app.buttons.matching(NSPredicate(format:"label == %@ OR label == %@", "Open","Choose")).firstMatch
        XCTAssertTrue(confirm.waitForExistence(timeout:14),app.debugDescription)
        XCTAssertTrue(confirm.isHittable && confirm.isEnabled)
        confirm.tap()
        expect("已导入副本 · Import-02",timeout:48)
        XCTAssertEqual(title.label,"Orchard.xcodeproj")
        let summary=editor.value as? String ?? ""
        XCTAssertTrue(summary.contains("Score.swift") && summary.contains("Window.m") && !summary.contains("Excluded.swift"),summary)
        capture("Project-opened")
        tap("run")
        expect("IPA 已导出",timeout:118)
        for marker in ["Orchard-01.ipa","Swift    0","Clang    0","LLD    0"] {output(marker)}
        capture("Project-built")
        print("HANDOFF_PROJECT_BUILD_PASS Orchard-01")
        closeOutput()
        menu("open","Import-01/DailyMeasure.swift")
        expect("已打开",timeout:30)
        XCTAssertEqual(editor.value as? String,"print(7 * 8)")
        capture("Source-reopened")
        print("HANDOFF_REOPEN_PASS")
        app.terminate()
    }
}
