import AppKit
import Foundation

// An actual Mac binary, never compiled against UIKit. Use the AppKit IndexPath extension.
@inline(never) func selectItem(_ index: Int, in group: Int) -> (Int, Int) {
    let location = IndexPath(item: index, section: group)
    return (location.item, location.section)
}

@MainActor
final class Browser: NSObject, NSApplicationDelegate {
    var window: NSWindow?
    var output: NSTextView?
    var name: NSTextField?
    var info: NSTextField?
    let names = ["Routes.swift", "Summary.swift", "Drink.swift"]
    let samples = [
        "let walks = [4, 7, 12, 19]\nlet result = walks.reduce(0, +)\nprint(result)\n",
        "func describe(_ km: Int) -> String {\n    \"Distance: \\(km) km\"\n}\n\nprint(describe(42))\n",
        "struct Drink {\n    let cups: Int\n    let amount: Int\n    var total: Int { cups * amount }\n}\n"
    ]
    func select(_ number: Int) {
        let pair = selectItem(number, in: 1)
        let idx = pair.0
        guard idx >= 0 && idx < names.count && pair.1 == 1 else {return}
        output?.string = samples[idx]
        name?.stringValue = names[idx]
        info?.stringValue = "Group \(pair.1)   ·   File \(idx+1) / \(names.count)"
        NSLog("STUDIO_SWIFT_SELECTED %d %d %@",pair.1,idx,names[idx])
    }
    @objc func lookup(_ field: NSSearchField) {
        let query = field.stringValue.lowercased()
        if let hit = names.firstIndex(where: { $0.lowercased().contains(query) }) {
            select(hit)
        } else if query.isEmpty { select(0) }
        else { info?.stringValue = "No match" }
    }
    @objc func choose(_ button: NSButton) {
        if let hit = names.firstIndex(of: button.title.trimmingCharacters(in: .whitespaces)) {select(hit)}
    }
    func applicationDidFinishLaunching(_ notification: Notification) {
        let frame = NSRect(x:0, y:0, width:820, height:640)
        let win = NSWindow(contentRect: frame, styleMask: [.titled, .closable, .resizable], backing: .buffered, defer: false)
        window = win
        win.title = "Studio Swift"
        let split = NSSplitView(frame: frame)
        split.isVertical = true
        let rail = NSView(frame:NSRect(x:0,y:0,width:236,height:640))
        let editor = NSView(frame:NSRect(x:0,y:0,width:584,height:640))
        split.addArrangedSubview(rail)
        split.addArrangedSubview(editor)
        win.contentView = split
        split.setPosition(236, ofDividerAt:0)
        let title = NSTextField(labelWithString:"Studio")
        title.frame = NSRect(x:20,y:32,width:182,height:48)
        title.font = NSFont.boldSystemFont(ofSize:29)
        title.textColor = NSColor.systemIndigo
        rail.addSubview(title)
        let search = NSSearchField(frame:NSRect(x:16,y:100,width:205,height:42))
        search.placeholderString = "Find file"
        search.target = self
        search.action = #selector(lookup(_:))
        rail.addSubview(search)
        for (i,file) in names.enumerated() {
            let b = NSButton(title:file,target:self,action:#selector(choose(_:)))
            b.frame = NSRect(x:16,y:CGFloat(175 + 54*i),width:205,height:46)
            rail.addSubview(b)
        }
        let header = NSTextField(labelWithString:"Source")
        header.font = NSFont.boldSystemFont(ofSize:22)
        header.textColor = NSColor.labelColor
        header.frame = NSRect(x:24,y:32,width:420,height:46)
        name = header
        editor.addSubview(header)
        let caption = NSTextField(labelWithString:"Source")
        caption.font = NSFont.systemFont(ofSize:14)
        caption.textColor = NSColor.secondaryLabelColor
        caption.frame = NSRect(x:24,y:78,width:400,height:33)
        editor.addSubview(caption)
        info = caption
        let code = NSTextView(frame:NSRect(x:8,y:130,width:535,height:463))
        code.isEditable = true
        output = code
        editor.addSubview(code)
        win.makeKeyAndOrderFront(nil)
        select(0)
        guard name?.stringValue == names[0],output?.string == samples[0] else {return}
        search.stringValue="summ"
        lookup(search)
        guard name?.stringValue == names[1],output?.string == samples[1] else {return}
        search.stringValue=""
        select(0)
        NSLog("STUDIO_SWIFT_READY")
        if CommandLine.arguments.contains("--mac-test") { NSApplication.shared.terminate(nil) }
    }
}
@main
struct Entry {
    @MainActor static func main() {
        let delegate=Browser()
        let app=NSApplication.shared
        app.delegate=delegate
        withExtendedLifetime(delegate) { app.run() }
    }
}
