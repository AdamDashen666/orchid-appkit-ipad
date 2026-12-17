import XCTest

final class EditorUI: XCTestCase {
    let app = XCUIApplication(bundleIdentifier: "org.localtest.orchideditor")
    func tap(_ name: String) {
        let button = app.buttons[name]
        XCTAssertTrue(button.waitForExistence(timeout: 5), "\(name)\n\(app.debugDescription)")
        button.tap()
    }
    func openRow(_ path: String) {
        #if ORCHID_FLAT_FILES
        tap(path)
        #else
        let table=app.tables["project-tree"].firstMatch
        XCTAssertTrue(table.waitForExistence(timeout:6))
        let row=table.cells["file:"+path].firstMatch
        for _ in 0..<4 {
            if row.exists && row.isHittable { break }
            if row.exists && row.frame.midY < table.frame.midY { table.swipeDown() }
            else { table.swipeUp() }
        }
        XCTAssertTrue(row.exists && row.isHittable,"Missing or obscured row "+path+"\n"+table.debugDescription)
        let before=row.value as? String
        if before=="Expanded" || before=="Collapsed" {
            let after=before=="Expanded" ? "Collapsed" : "Expanded"
            print("ORCHID_FOLDER_BEFORE",path,before ?? "",row.frame)
            let expected=NSPredicate(format:"value == %@",after)
            // Aim at the name, not the margin or a neighbouring disclosure.
            row.coordinate(withNormalizedOffset:CGVector(dx:0.36,dy:0.5)).tap()
            func changed(_ seconds:TimeInterval) -> Bool {
                return XCTWaiter.wait(for:[XCTNSPredicateExpectation(predicate:expected,object:row)],timeout:seconds) == .completed
            }
            if !changed(4) {
                capture("Folder-Observation")
                // Only retry on the unchanged visible element, using its disclosure.
                guard row.exists && row.isHittable && row.value as? String==before else {
                    XCTFail("Unknown folder state: "+path+" "+table.debugDescription)
                    return
                }
                print("ORCHID_FOLDER_UNCHANGED",path,before ?? "",row.frame)
                row.coordinate(withNormalizedOffset:CGVector(dx:0.10,dy:0.5)).tap()
                XCTAssertTrue(changed(8),table.debugDescription)
            }
            print("ORCHID_FOLDER_AFTER",path,after)
        } else {
            row.tap()
        }
        #endif
    }
    func expect(_ value: String, timeout: TimeInterval=10) {
        let message=app.staticTexts["status"]
        let ready=NSPredicate(format: "label CONTAINS %@ OR label CONTAINS %@ OR label CONTAINS %@ OR label CONTAINS %@", value,"运行失败","编译失败","链接失败")
        // WKWebView can spend a full minute starting the replacement web
        // process after the fourth task. Do not expire before Runner's real
        // 150 s compile and 15 s execution deadlines. Keep short UI deadlines.
        let budgets=["运行完成","正在运行","编译失败","测试通过","已导出","查询完成","补全结果","类型检查通过"]
        let seconds=budgets.contains(value) ? max(178,timeout) :
                    (value.hasPrefix("已导入副本") ? max(135,timeout) : timeout)
        let ok=XCTWaiter.wait(for:[XCTNSPredicateExpectation(predicate: ready, object:message)],timeout:seconds)
        // A Files picker dismissal can hold a single accessibility query past
        // the deadline. Re-read only the requested observable. Do not re-tap
        // import, build or save. An absent or different value remains a failure.
        var confirmed=ok == .completed
        if ok == .timedOut && value.hasPrefix("已导入副本") {
            let exact=app.staticTexts.matching(identifier:"status").matching(NSPredicate(format:"label == %@",value))
            confirmed=exact.firstMatch.waitForExistence(timeout:18)
            print("FILES_FRESH_STATUS",confirmed)
        }
        let observed=message.exists ? message.label : "no status"
        if !confirmed || !observed.contains(value) {
            capture("Failure")
            let console=app.textViews["console"].firstMatch
            print("STATUS_FAILED",observed,console.exists ? (console.value as? String ?? "") : "no output")
            XCTFail("Expected \(value), saw \(observed)")
        }
        print("STATUS",observed)
    }
    func capture(_ title: String) {
        let attachment=XCTAttachment(screenshot:XCUIScreen.main.screenshot())
        attachment.name=title
        attachment.lifetime = .keepAlways
        add(attachment)
    }
    func output(_ text: String) {
        let console=app.textViews["console"]
        XCTAssertTrue(console.waitForExistence(timeout:5),app.debugDescription)
        let value=console.value as? String ?? ""
        print("CONSOLE",value.prefix(600))
        XCTAssertTrue(value.contains(text), "Expected \(text), got \(value.prefix(600))")
    }
    func menu(_ name: String, _ title: String) {
        tap(name)
        let option=app.descendants(matching:.any).matching(NSPredicate(format:"label CONTAINS %@",title))
        if !option.firstMatch.waitForExistence(timeout:8) {
            let button=app.buttons[name].firstMatch
            capture("Menu-state")
            // A synthetic tap can be ignored while a prior presentation closes.
            // Retry once only if the toolbar has focus and no menu opened.
            let openMenu=app.collectionViews.allElementsBoundByIndex.contains {
                $0.buttons.allElementsBoundByIndex.contains { $0.isHittable }
            }
            if !openMenu && app.menus.count==0 && button.exists && button.isHittable && !option.firstMatch.exists {
                print("MENU_CLOSED_RETRY",name)
                button.tap()
            }
        }
        XCTAssertTrue(option.firstMatch.waitForExistence(timeout:10),app.debugDescription)
        sleep(1)
        for attempt in 0...4 {
            let matches=option.allElementsBoundByIndex.filter{$0.elementType != .textView && $0.isHittable}
            if let match=matches.last {
                match.tap()
                return
            }
            // A long UIMenu is clipped above the keyboard on iPadOS 27.2.
            // Scroll within its visible first rows, never the underlying editor.
            let menus=app.collectionViews.allElementsBoundByIndex.filter {
                !$0.buttons.allElementsBoundByIndex.filter { $0.isHittable }.isEmpty
            }
            guard attempt<4, let list=menus.last else { break }
            let rows=list.buttons.allElementsBoundByIndex.filter { $0.isHittable }
            guard rows.count>=3 else { break }
            let from=rows[rows.count-2].coordinate(withNormalizedOffset:CGVector(dx:0.5,dy:0.5))
            let to=rows[1].coordinate(withNormalizedOffset:CGVector(dx:0.5,dy:0.5))
            guard from.screenPoint.y>to.screenPoint.y+12 else { break }
            print("MENU_REVEAL",title,attempt+1,rows.count)
            from.press(forDuration:0.08,thenDragTo:to,withVelocity:.slow,thenHoldForDuration:0.2)
        }
        capture("Menu-Failure")
        XCTFail("No visible menu choice for \(title)\n\(app.debugDescription)")
    }
    #if ORCHID_CAPTURE_OBJECTS
    // The editor is the unchanged simulator archive. Only the UI test is new.
    func testObjectIdentity() {
        continueAfterFailure=false
        app.launch()
        XCTAssertTrue(app.textViews["source"].waitForExistence(timeout:25))
        func build(_ file: String) {
            tap("run")
            let log=app.textViews["console"]
            XCTAssertTrue(log.waitForExistence(timeout:10))
            let match=NSPredicate(format:"value CONTAINS %@",file)
            let status=XCTWaiter.wait(for:[XCTNSPredicateExpectation(predicate:match,object:log)],timeout:120)
            XCTAssertEqual(status,.completed,String(describing:log.value))
            expect("IPA 已导出",timeout:15)
            output(file)
            output("Swift Build · 构建完成")
            output("LLD    0")
            print("ORCHID_OBJECT_BUILD",file)
        }
        menu("tools","新建 iPad 原生示例")
        expect("原生示例")
        XCTAssertEqual(app.staticTexts["file"].label,"Score.swift")
        build("Orchard-01.ipa")
        print("ORCHID_OBJECT_SEED_PASS")
        menu("open","Orchard-01/Orchard.xcodeproj")
        expect("工程摘要")
        build("Orchard-02.ipa")
        build("Orchard-03.ipa")
        menu("tools","新建多文件 iPad 工程")
        expect("多文件示例")
        menu("open","Pulse-01/Pulse.xcodeproj")
        expect("工程摘要")
        build("Pulse-01.ipa")
        build("Pulse-02.ipa")
        print("ORCHID_OBJECT_FOUR_PASS")
    }
    #endif
    func testEditAndReopen() {
        continueAfterFailure=false
        app.launch()
        let editor=app.textViews["source"]
        XCTAssertTrue(editor.waitForExistence(timeout:15),app.debugDescription)
        tap("check")
        expect("语法通过")
        tap("run")
        expect("运行完成",timeout:130)
        output("Cedar Ridge · 4.2 km")
        output("Silver Lake · 7.8 km")
        capture("Swift-Output")
        #if !ORCHID_FLAT_FILES
        openRow("Sample")
        let sample=app.cells["file:Sample/main.swift"]
        XCTAssertTrue(sample.waitForExistence(timeout:10),app.tables["project-tree"].debugDescription)
        capture("File-Tree")
        openRow("Sample")
        XCTAssertFalse(sample.exists)
        let field=app.descendants(matching:.any)["search"]
        XCTAssertTrue(field.waitForExistence(timeout:5))
        field.tap()
        field.typeText("distance")
        let distance=app.cells["file:TrailStats/Support/Distance.swift"]
        XCTAssertTrue(distance.waitForExistence(timeout:5))
        XCTAssertFalse(app.cells["file:Check.swift"].exists)
        capture("File-Filter")
        field.typeText("zzz")
        XCTAssertTrue(app.staticTexts["no-matches"].waitForExistence(timeout:5))
        tap("all-files")
        XCTAssertTrue(app.cells["file:Check.swift"].waitForExistence(timeout:5))
        if !sample.exists { openRow("Sample") }
        print("ORCHID_FILE_TREE_PASS nested selection, live search, empty and reset")
        #endif
        openRow("Sample/main.swift")
        tap("run")
        expect("运行完成",timeout:80)
        output("Square: 81")
        capture("Multi-File")
        print("ORCHID_WASM_PASS")
        menu("tools","查找引用")
        expect("查询完成",timeout:60)
        output("Math.swift:1:6")
        output("main.swift:1:1")
        menu("tools","跳到定义")
        expect("查询完成",timeout:60)
        output("Math.swift:1:6")
        menu("choices","Math.swift:1:6")
        expect("已定位到第 1 行")
        XCTAssertEqual(app.staticTexts["file"].label,"Math.swift")
        XCTAssertTrue((editor.value as? String)?.hasPrefix("func showSquare")==true)
        capture("Definition")
        print("ORCHID_NAVIGATION_PASS")
        #if !ORCHID_FLAT_FILES
        if !app.cells["file:TrailStats/TrailStats.xcodeproj"].exists { openRow("TrailStats") }
        #endif
        openRow("TrailStats/TrailStats.xcodeproj")
        expect("工程摘要")
        XCTAssertTrue((editor.value as? String)?.contains("Support/Distance.swift")==true)
        XCTAssertFalse((editor.value as? String)?.contains("Excluded.swift")==true)
        tap("run")
        expect("运行完成",timeout:90)
        output("Total: 42 km")
        capture("Project")
        print("ORCHID_PROJECT_PASS")
        tap("export")
        expect("已导出",timeout:90)
        output("TrailStats-01.wasm")
        capture("Export")
        tap("export")
        expect("已导出",timeout:90)
        output("TrailStats-02.wasm")
        print("ORCHID_EXPORT_PASS")
        tap("new")
        XCTAssertEqual(app.staticTexts["file"].label,"Draft-01.swift")
        editor.tap()
        let good="let value = 42\nprint(value)"
        editor.typeText(good)
        expect("未保存")
        #if !ORCHID_FLAT_FILES
        openRow("Check.swift")
        expect("请先保存")
        XCTAssertEqual(editor.value as? String,good)
        print("ORCHID_TREE_DIRTY_PASS")
        #if ORCHID_FILES_PANEL
        menu("open","导入单个文件")
        expect("请先保存")
        XCTAssertEqual(editor.value as? String,good)
        XCTAssertFalse(app.buttons["Cancel"].firstMatch.exists)
        print("ORCHID_IMPORT_DIRTY_PASS")
        #endif
        #endif
        tap("new")
        expect("请先保存")
        tap("check")
        expect("语法通过")
        tap("types")
        expect("类型检查通过",timeout:40)
        tap("run")
        expect("运行完成",timeout:60)
        output("42")
        tap("save")
        expect("已保存")
        openRow("Trails.swift")
        XCTAssertTrue((editor.value as? String)?.contains("struct Trail") == true)
        tap("open")
        let row=app.descendants(matching:.any).matching(NSPredicate(format:"label == %@", "Draft-01.swift")).firstMatch
        XCTAssertTrue(row.waitForExistence(timeout:5))
        sleep(1)
        let available=app.descendants(matching:.any).matching(NSPredicate(format:"label == %@", "Draft-01.swift")).allElementsBoundByIndex.filter { $0.isHittable }
        XCTAssertFalse(available.isEmpty,app.debugDescription)
        available.last?.tap()
        XCTAssertEqual(editor.value as? String,good)
        app.terminate()
        app.launch()
        XCTAssertTrue(editor.waitForExistence(timeout:10))
        XCTAssertEqual(editor.value as? String,good)
        tap("new")
        editor.tap()
        editor.typeText("let value =")
        tap("check")
        expect("第 1 行")
        tap("save")
        expect("已保存")
        tap("new")
        tap("split")
        let panes=app.textViews.matching(identifier:"source")
        let feedback=app.staticTexts.matching(identifier:"status")
        let saves=app.buttons.matching(identifier:"save")
        XCTAssertTrue(panes.element(boundBy:1).waitForExistence(timeout:5))
        let left=panes.element(boundBy:0), right=panes.element(boundBy:1)
        XCTAssertLessThan(left.frame.midX,right.frame.midX)
        left.tap()
        left.typeText("let left = 1")
        saves.element(boundBy:0).tap()
        XCTAssertEqual(feedback.element(boundBy:0).label,"已保存")
        right.tap()
        right.typeText("let right = 2")
        app.buttons.matching(identifier:"run").element(boundBy:0).tap()
        XCTAssertTrue(feedback.element(boundBy:0).label.contains("请先保存另一栏"))
        print("ORCHID_DIRTY_GUARD_PASS")
        saves.element(boundBy:1).tap()
        XCTAssertTrue(feedback.element(boundBy:1).label.contains("原文件已变动"))
        #if ORCHID_CLOSE_SHEET
        func answer(_ text:String, _ screenshot:String) {
            app.buttons.matching(identifier:"split").element(boundBy:1).tap()
            let sheet=app.alerts.firstMatch
            XCTAssertTrue(sheet.waitForExistence(timeout:8))
            XCTAssertTrue(sheet.staticTexts["第二栏有未保存的更改"].exists)
            XCTAssertTrue(sheet.buttons["继续编辑"].exists && sheet.buttons["存副本并收起"].exists)
            capture(screenshot)
            sheet.buttons[text].tap()
            let gone=XCTNSPredicateExpectation(predicate:NSPredicate(format:"exists == false"),object:sheet)
            XCTAssertEqual(XCTWaiter.wait(for:[gone],timeout:7),.completed)
        }
        answer("继续编辑","Keep-Changes")
        XCTAssertEqual(panes.count,2)
        XCTAssertEqual(feedback.element(boundBy:1).label,"编辑已保留")
        XCTAssertEqual(left.value as? String,"let left = 1")
        XCTAssertEqual(right.value as? String,"let right = 2")
        capture("Split")
        answer("存副本并收起","Save-Copy")
        expect("副本已保存 · Draft-04.swift")
        XCTAssertEqual(panes.count,1)
        XCTAssertEqual(editor.value as? String,"let left = 1")
        print("ORCHID_CLOSE_SHEET_PASS")
        print("SPLIT_CONFLICT_PASS")
        #else
        app.buttons.matching(identifier:"split").element(boundBy:1).tap()
        XCTAssertEqual(panes.count,2)
        app.buttons.matching(identifier:"copy").element(boundBy:1).tap()
        XCTAssertEqual(left.value as? String,"let left = 1")
        XCTAssertEqual(right.value as? String,"let right = 2")
        print("SPLIT_CONFLICT_PASS")
        capture("Split")
        app.buttons.matching(identifier:"split").element(boundBy:1).tap()
        #endif
        tap("new")
        editor.tap()
        editor.typeText("let answer: String = 42")
        tap("check")
        expect("语法通过")
        tap("types")
        expect("编译失败",timeout:90)
        output("cannot convert")
        capture("Swift-Error")
        menu("choices","Draft-05.swift:1:")
        expect("已定位到第 1 行")
        capture("Diagnostic")
        print("ORCHID_DIAGNOSTIC_PASS")
        print("ORCHID_TYPE_ERROR_PASS")
        tap("save")
        tap("new")
        editor.tap()
        editor.typeText("while true {}")
        tap("run")
        expect("正在运行",timeout:50)
        tap("run")
        expect("已停止")
        print("ORCHID_STOP_PASS")
        tap("save")
        openRow("Trails.swift")
        tap("run")
        expect("运行完成",timeout:130)
        output("Cedar Ridge")
        print("ORCHID_RESTART_PASS")
        tap("new")
        editor.tap()
        editor.typeText("let word = \"swift\"\nprint(word.uppe")
        tap("complete")
        expect("补全结果",timeout:70)
        output("uppercased()")
        capture("Completion")
        menu("choices","uppercased()")
        expect("已补全")
        XCTAssertEqual(editor.value as? String,"let word = \"swift\"\nprint(word.uppercased()")
        editor.typeText(")")
        tap("run")
        expect("运行完成",timeout:80)
        output("SWIFT")
        tap("save")
        menu("tools","文件大纲")
        expect("查询完成",timeout:60)
        output("word")
        menu("choices","main.swift:1:")
        expect("已定位到第 1 行")
        print("ORCHID_SOURCEKIT_PASS")
        openRow("JSON.swift")
        tap("run")
        expect("运行完成",timeout:125)
        output("16")
        capture("Foundation")
        print("ORCHID_FOUNDATION_PASS")
        openRow("Check.swift")
        menu("tools","运行测试")
        expect("测试通过",timeout:125)
        output("Test total() passed")
        capture("Testing")
        print("ORCHID_TESTING_PASS")
        #if ORCHID_COMPONENTS
        let checkName=app.staticTexts["file"].label
        let checkCode=editor.value as? String
        menu("tools","检查本机组件")
        expect("组件检查通过",timeout:55)
        for text in ["Orchid-components-01.json","OrcCC","AppKitShim","OrchidPlan","132 / 132"] { output(text) }
        XCTAssertEqual(app.staticTexts["file"].label,checkName)
        XCTAssertEqual(editor.value as? String,checkCode)
        capture("Components")
        print("ORCHID_COMPONENTS_PASS")
        #endif
        menu("tools","新建 iPad 原生示例")
        expect("原生示例")
        XCTAssertEqual(app.staticTexts["file"].label,"Score.swift")
        tap("run")
        expect("IPA 已导出",timeout:60)
        output("Orchard-01.ipa")
        output("arm64-apple-ios17.0")
        output("LLD    0")
        #if ORCHID_STUDIO_GRAPH
        output("Swift Build · Swift")
        output("Swift Build · Clang")
        output("Swift Build · Link")
        output("Swift Build · 构建完成")
        #if ORCHID_COMPONENTS
        XCTAssertFalse((app.textViews["console"].value as? String ?? "").contains("CoreText note: Client requested name"))
        #endif
        print("ORCHID_STUDIO_PASS Orchard")
        #endif
        capture("Native")
        menu("open","Orchard-01/Orchard.xcodeproj")
        expect("工程摘要")
        XCTAssertTrue((editor.value as? String)?.contains("iPadOS 17+")==true)
        XCTAssertTrue((editor.value as? String)?.contains("Window.m")==true)
        XCTAssertFalse((editor.value as? String)?.contains("Excluded.swift")==true)
        tap("export")
        expect("IPA 已导出",timeout:60)
        output("Orchard-02.ipa")
        capture("App-Project")
        print("ORCHID_APP_PROJECT_PASS")
        print("ORCHID_NATIVE_PASS")
        menu("open","Orchard-01/Score.swift")
        expect("已打开")
        menu("tools","全选代码")
        expect("已全选")
        let bad="let example: Int32 = \"wrong\""
        editor.typeText(bad)
        XCTAssertEqual(editor.value as? String,bad)
        tap("run")
        expect("原生构建失败",timeout:50)
        output("Score.swift:1:")
        output("cannot convert")
        #if ORCHID_STUDIO_GRAPH
        output("Swift Build · 已停止")
        print("ORCHID_STUDIO_ERROR_PASS Orchard")
        #endif
        capture("Build-Error")
        menu("choices","Score.swift:1:")
        expect("已定位到第 1 行")
        print("ORCHID_NATIVE_DIAGNOSTIC_PASS")
        menu("tools","全选代码")
        expect("已全选")
        let changed="@_silgen_name(\"orchid_score\")\npublic func score(_ a:Int32,_ b:Int32)->Int32 { a &* b &+ 3 }"
        editor.typeText(changed)
        XCTAssertEqual(editor.value as? String,changed)
        tap("save")
        expect("已保存")
        tap("run")
        expect("IPA 已导出",timeout:70)
        output("Orchard-03.ipa")
        output("LLD    0")
        capture("Rebuilt")
        print("ORCHID_RECOVERY_PASS")
        menu("tools","新建多文件 iPad 工程")
        expect("多文件示例")
        XCTAssertEqual(app.staticTexts["file"].label,"Water.swift")
        XCTAssertTrue((editor.value as? String)?.contains("let milliliters = 250")==true)
        capture("Water")
        menu("open","Pulse-01/Pulse.xcodeproj")
        expect("工程摘要")
        XCTAssertTrue((editor.value as? String)?.contains("同步文件夹")==true)
        print("ORCHID_SYNC_PASS")
        XCTAssertTrue((editor.value as? String)?.contains("Support/Controls.m")==true)
        XCTAssertTrue((editor.value as? String)?.contains("Support/Canvas.swift")==true)
        XCTAssertTrue((editor.value as? String)?.contains("Support/Progress.c")==true)
        XCTAssertFalse((editor.value as? String)?.contains("Excluded.swift")==true)
        tap("run")
        expect("IPA 已导出",timeout:70)
        output("Pulse-01.ipa")
        #if ORCHID_STUDIO_GRAPH
        output("Swift Build · 构建完成")
        print("ORCHID_STUDIO_PASS Pulse")
        #endif
        output("4 个源文件")
        output("LLD    0")
        #if ORCHID_REFINED_CONSOLE
        let pulseConsole=app.textViews["console"].value as? String ?? ""
        XCTAssertTrue(pulseConsole.contains("Pulse-01.ipa"))
        XCTAssertFalse(pulseConsole.contains("CoreText note:"))
        print("ORCHID_PULSE_CONSOLE_PASS")
        #endif
        capture("Pulse-Project")
        print("ORCHID_PULSE_PASS")
        // Archived builds 14 and older do not include the workspace sample.
        #if ORCHID_LEGACY_REPLAY
        do {
            print("ORCHID_UI_PASS")
            return
        }
        #else
        menu("tools","新建工作区示例")
        expect("工作区摘要")
        XCTAssertEqual(app.staticTexts["file"].label,"Expedition.xcworkspace")
        let overview = editor.value as? String ?? ""
        XCTAssertTrue(overview.contains("2 个工程") && overview.contains("Support/Distance.swift"))
        XCTAssertTrue(overview.contains("Window.m") && !overview.contains("Excluded.swift"))
        tap("save")
        expect("只读")
        tap("run")
        expect("选择工作区工程")
        output("Trails/TrailStats.xcodeproj")
        output("Orchard/Orchard.xcodeproj")
        capture("Workspace")
        menu("choices","Trails/TrailStats.xcodeproj")
        expect("工程摘要")
        XCTAssertEqual(app.staticTexts["file"].label,"TrailStats.xcodeproj")
        tap("run")
        expect("运行完成",timeout:125)
        output("Total: 42 km")
        capture("Member-WASI")
        menu("tools","返回工作区")
        expect("工作区摘要")
        tap("export")
        expect("选择工作区工程")
        menu("choices","Orchard/Orchard.xcodeproj")
        expect("工程摘要")
        XCTAssertEqual(app.staticTexts["file"].label,"Orchard.xcodeproj")
        tap("run")
        expect("IPA 已导出",timeout:80)
        output("Orchard-04.ipa")
        output("LLD    0")
        capture("Member-IPA")
        print("ORCHID_WORKSPACE_PASS TrailStats 42 Orchard-04")
        #if ORCHID_FILES_PANEL
        let previousDocument=app.staticTexts["file"].label
        let originalText=editor.value as? String
        for selection in ["导入单个文件","导入工程文件夹"] {
            menu("open",selection)
            let cancel=app.buttons["Cancel"].firstMatch
            XCTAssertTrue(cancel.waitForExistence(timeout:65),app.debugDescription)
            capture(selection=="导入单个文件" ? "Pick-One" : "Pick-Folder")
            XCTAssertTrue(cancel.isHittable)
            cancel.tap()
            expect("已取消导入",timeout:22)
            XCTAssertEqual(app.staticTexts["file"].label,previousDocument)
            XCTAssertEqual(editor.value as? String,originalText)
        }
        print("ORCHID_IMPORT_CANCEL_PASS")
        #endif
        print("ORCHID_UI_PASS")
        #endif
    }
}

// A single tap can precede the next accessibility snapshot. Wait for the
// expected value without replaying the gesture or accepting other values.
private func expectChildLabel(_ element: XCUIElement, _ expected: String,
                              file: StaticString = #filePath, line: UInt = #line) {
    let observation = XCTNSPredicateExpectation(predicate: NSPredicate(format: "label == %@", expected),
                                               object: element)
    let result = XCTWaiter.wait(for: [observation], timeout: 8)
    XCTAssertEqual(result, .completed, "Expected \(expected), saw \(element.label)", file: file, line: line)
    XCTAssertEqual(element.label, expected, file: file, line: line)
}

final class RebuiltChildUI: XCTestCase {
    func testEditedProgram() {
        continueAfterFailure=false
        let child=XCUIApplication(bundleIdentifier:"org.localtest.orchidchild")
        child.launch()
        let distance=child.staticTexts["distance"]
        XCTAssertTrue(distance.waitForExistence(timeout:12),child.debugDescription)
        XCTAssertEqual(distance.label,"45 km")
        XCTAssertTrue(child.buttons["plus"].isHittable)
        child.buttons["plus"].tap()
        expectChildLabel(distance,"52 km")
        let attachment=XCTAttachment(screenshot:XCUIScreen.main.screenshot())
        attachment.name="Updated-52"
        attachment.lifetime = .keepAlways
        add(attachment)
        child.buttons["reset"].tap()
        expectChildLabel(distance,"45 km")
        print("ORCHARD_EDIT_PASS 45 52 45")
        child.terminate()
    }
}

final class OrchardChildUI: XCTestCase {
    func water(_ identifier:String, _ name:String) {
        let child=XCUIApplication(bundleIdentifier:identifier)
        child.launch()
        let amount=child.staticTexts["amount"]
        XCTAssertTrue(amount.waitForExistence(timeout:12),child.debugDescription)
        XCTAssertEqual(amount.label,"750 mL")
        XCTAssertTrue(child.staticTexts["饮水记录"].exists)
        let more=child.buttons["plus"], less=child.buttons["minus"]
        more.tap()
        expectChildLabel(amount,"1000 mL")
        XCTAssertTrue(child.staticTexts.matching(NSPredicate(format:"label CONTAINS %@", "50%")).firstMatch.exists)
        let attachment=XCTAttachment(screenshot:XCUIScreen.main.screenshot())
        attachment.name=name
        attachment.lifetime = .keepAlways
        add(attachment)
        child.buttons["reset"].tap()
        expectChildLabel(amount,"0 mL")
        less.tap()
        expectChildLabel(amount,"0 mL")
        more.tap()
        expectChildLabel(amount,"250 mL")
        print("PULSE_INTERACTION_PASS",identifier,"750 1000 0 0 250")
        child.terminate()
    }
    func verify(_ identifier:String, _ name:String) {
        let child=XCUIApplication(bundleIdentifier:identifier)
        child.launch()
        let distance=child.staticTexts["distance"]
        XCTAssertTrue(distance.waitForExistence(timeout:12),child.debugDescription)
        XCTAssertEqual(distance.label,"42 km")
        let more=child.buttons["plus"], less=child.buttons["minus"]
        XCTAssertTrue(more.isHittable && less.isHittable,child.debugDescription)
        more.tap()
        expectChildLabel(distance,"49 km")
        let attachment=XCTAttachment(screenshot:XCUIScreen.main.screenshot())
        attachment.name=name
        attachment.lifetime = .keepAlways
        add(attachment)
        less.tap()
        expectChildLabel(distance,"42 km")
        less.tap()
        expectChildLabel(distance,"35 km")
        child.buttons["reset"].tap()
        expectChildLabel(distance,"42 km")
        print("ORCHARD_INTERACTION_PASS",identifier,"42 49 42 35 42")
        child.terminate()
    }
    func testGeneratedApplicationAndControl(){
        continueAfterFailure=false
        verify("org.localtest.orchardreference","Xcode-49")
        verify("org.localtest.orchidchild","Orchid-49")
        water("org.localtest.pulsereference","Xcode-Water")
        water("org.localtest.orchidchild.pulse","Orchid-Water")
    }
    #if ORCHID_CROSS
    func testWindowsWater() {
        continueAfterFailure=false
        water("org.localtest.orchidchild.pulse","Orchid-Water")
    }
    func testWindowsOrchard() {
        continueAfterFailure=false
        verify("org.localtest.orchidchild","Orchid-49")
    }
    #endif
}
