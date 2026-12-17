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
        let found=cancel.waitForExistence(timeout:65)
        sleep(1)
        capture(pic)
        if !found {print(app.debugDescription)}
        XCTAssertTrue(found && cancel.isHittable)
    }
    func cancel() {
        app.buttons["Cancel"].firstMatch.tap()
        state("Cancelled")
    }
    func findInBrowser(_ prefix:String) -> XCUIElement {
        return app.descendants(matching:.any).matching(NSPredicate(format:"label BEGINSWITH[c] %@",prefix)).firstMatch
    }
    func saveCopies(_ owner:XCUIApplication) {
        let transfer=owner.buttons["copy-to-files"].firstMatch
        XCTAssertTrue(transfer.waitForExistence(timeout:12))
        transfer.tap()
        let cancel=owner.buttons["Cancel"].firstMatch
        guard cancel.waitForExistence(timeout:80) else {
            capture("Files-export-failed")
            XCTFail(owner.debugDescription)
            return
        }
        sleep(2)
        capture("Files-export-start")
        let location=owner.descendants(matching:.any).matching(NSPredicate(format:"label == %@", "On My iPad")).firstMatch
        if location.waitForExistence(timeout:12) && location.isHittable { location.tap() }
        sleep(2)
        capture("Files-export-local")
        let save=owner.buttons.matching(NSPredicate(format:"label IN %@",["Save","Copy","Export"] as NSArray)).firstMatch
        guard location.exists && save.waitForExistence(timeout:18) && save.isHittable && save.isEnabled else {
            print("FILES_SAVE_TREE",owner.debugDescription)
            XCTFail("No local export destination")
            return
        }
        print("FILES_EXPORT_PANEL",save.label)
        save.tap()
        let state=owner.staticTexts["seed"].firstMatch
        let wait=XCTNSPredicateExpectation(predicate:NSPredicate(format:"label == %@", "Saved 2"),object:state)
        if XCTWaiter.wait(for:[wait],timeout:40) != .completed {
            capture("Files-export-failed")
            print("FILES_SAVE_TREE",owner.debugDescription)
            XCTFail("Missing confirmation for both items")
            return
        }
        print("FILES_EXPORT_COPIES",state.label)
        capture("Files-export-done")
    }
    // The centre of a tall Files grid cell overlaps the name and metadata.
    // Target the icon in that cell. A list row uses the ordinary accessible tap.
    func selectItem(_ item:XCUIElement) {
        XCTAssertTrue(item.waitForExistence(timeout:6))
        XCTAssertTrue(item.isEnabled)
        XCTAssertTrue(item.isHittable)
        let rect=item.frame
        print("FILES_SELECT",item.label,rect)
        let title=item.staticTexts.firstMatch
        if rect.height < 105 && title.exists && title.isHittable && title.label.count>0 {
            title.tap()
        } else if rect.height > 105 && rect.width > 50 {
            // In the remote Files panel a cell may have a different parent
            // frame in the accessibility tree. Use the observed screen rect.
            let appRect=app.frame
            let point=CGPoint(x:rect.midX,y:rect.minY+rect.height*0.26)
            guard appRect.contains(point) else { XCTFail("item outside app");return }
            let anchor=app.coordinate(withNormalizedOffset:.zero)
            anchor.withOffset(CGVector(dx:point.x-appRect.minX,dy:point.y-appRect.minY)).tap()
        } else {
            item.tap()
        }
    }
    func navigateToExample() {
        // On a newly booted device the first chooser may ignore directoryURL.
        var openedLocal=false
        var tried:[String:Int]=[:]
        func enter(_ cell:XCUIElement,_ key:String) -> Bool {
            let expand=cell.buttons["DisclosureTriangle"].firstMatch
            if cell.frame.height < 105 && expand.exists && tried["row-"+key]==nil {
                let rect=expand.frame
                let appRect=app.frame
                guard rect.width>5 && rect.height>5 && cell.frame.contains(rect) && appRect.contains(rect) else {return false}
                print("FILES_EXPAND",key,rect,expand.isHittable)
                if expand.isHittable {expand.tap()}
                else {
                    let top=app.coordinate(withNormalizedOffset:.zero)
                    top.withOffset(CGVector(dx:rect.midX-appRect.minX,dy:rect.midY-appRect.minY)).tap()
                }
                sleep(2)
                capture("Files-branch-"+key)
                tried["row-"+key]=1
                return true
            }
            switch tried[key,default:0] {
            case 0:selectItem(cell)
            case 1:
                capture("Files-unchanged-"+key)
                print("FILES_NAV_UNCHANGED",key,cell.frame)
                cell.doubleTap()
            case 2:
                // A fresh iPadOS 27 picker can keep the icon grid after
                // tapping the app container. Try its accessible list mode.
                let mode=app.buttons["DOC.itemCollectionMenuButton.Icons"].firstMatch
                guard mode.exists && mode.isHittable else {return false}
                mode.tap()
                let list=app.buttons["List"].firstMatch
                if !list.waitForExistence(timeout:6) || !list.isHittable {
                    capture("Files-modes")
                    print("FILES_MODES",app.debugDescription)
                    return false
                }
                list.tap()
                sleep(2)
                capture("Files-list")
                print("FILES_LIST_VIEW",key)
            case 3:
                guard cell.exists && cell.isHittable && cell.frame.height < 105 else {return false}
                selectItem(cell)
            case 4:
                capture("Files-row-"+key)
                guard cell.exists && cell.isHittable && cell.frame.height < 105 else {return false}
                let label=cell.staticTexts.firstMatch
                guard label.exists && label.isHittable else {return false}
                label.doubleTap()
            case 5:
                // On a slow File Provider the folder can still be present
                // after row selection. Use its own context menu if available.
                guard cell.exists && cell.isHittable else {return false}
                cell.press(forDuration:1.0)
                sleep(2)
                capture("Files-context")
                print("FILES_CONTEXT",app.debugDescription)
                let open=app.buttons["Open"].firstMatch
                guard open.exists && open.isHittable && open.isEnabled else {return false}
                open.tap()
            default:return false
            }
            tried[key,default:0] += 1
            return true
        }
        var retries=0
        for _ in 0..<19 {
            let retry=app.buttons["Try Again"].firstMatch
            if retry.exists && retry.isHittable && app.staticTexts["Content Unavailable"].firstMatch.exists {
                guard retries<2 else {break}
                retries += 1
                capture("Files-unavailable")
                print("FILES_UNAVAILABLE",retries)
                retry.tap()
                sleep(3)
                capture("Files-retried")
                continue
            }
            if findInBrowser("Distance").exists || findInBrowser("Field Notes").exists {return}
            let examples=findInBrowser("Examples")
            let folder=findInBrowser("Studio Source")
            if examples.exists && examples.isHittable {
                if !enter(examples,"examples") {break}
            } else if folder.exists && folder.isHittable {
                if !enter(folder,"source") {break}
            }
            else {
                let location=findInBrowser("On My iPad")
                if !openedLocal && location.exists && location.isHittable {
                    location.tap()
                    openedLocal=true
                    sleep(1)
                    capture("Files-local")
                }
            }
            sleep(1)
        }
        capture("Files-failure")
        print("FILES_NAVIGATION",app.debugDescription)
    }
    func testFiles() {
        continueAfterFailure=false
        let source=XCUIApplication(bundleIdentifier:"org.localtest.macprobe.origin")
        source.launch()
        let seed=source.staticTexts["seed"].firstMatch
        XCTAssertTrue(seed.waitForExistence(timeout:25))
        XCTAssertTrue(seed.label.contains("Distance.swift"))
        capture("Files-source")
        if ProcessInfo.processInfo.operatingSystemVersion.majorVersion >= 27 {saveCopies(source)}
        source.terminate()
        print("FILES_CROSS_APP_FIXTURE")
        app.launchArguments=[]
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
        selectItem(items.firstMatch)
        sleep(1)
        let open=app.buttons["Open"].firstMatch
        if open.waitForExistence(timeout:2) && open.isHittable && open.isEnabled { open.tap() }
        else if app.buttons["Cancel"].firstMatch.exists && items.firstMatch.exists && items.firstMatch.isHittable {
            capture("Files-pending")
            print("FILES_PENDING",items.firstMatch.debugDescription)
            items.firstMatch.doubleTap()
        }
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
        selectItem(dir)
        sleep(1)
        capture("Files-folder-open")
        let confirm=app.buttons.matching(NSPredicate(format:"label == %@ OR label == %@", "Open","Choose")).firstMatch
        XCTAssertTrue(confirm.waitForExistence(timeout:8),app.debugDescription)
        XCTAssertTrue(confirm.isEnabled && confirm.isHittable)
        confirm.tap()
        state("Copied")
        XCTAssertEqual(selection.label,"Import-02/main.swift")
        capture("Files-copied")
        print("FILES_FOLDER_COPY_PASS")
    }
}
