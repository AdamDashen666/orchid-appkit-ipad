import UIKit
import Foundation

@main
final class AppDelegate:UIResponder,UIApplicationDelegate {
    func application(_ application:UIApplication,configurationForConnecting connection:UISceneSession,
                     options:UIScene.ConnectionOptions)->UISceneConfiguration {
        let config=UISceneConfiguration(name:"Orchid",sessionRole:connection.role)
        config.delegateClass=ForgeScene.self
        return config
    }
}
@objc(OrchidForgeScene)
final class ForgeScene:UIResponder,UIWindowSceneDelegate {
    var window:UIWindow?
    func scene(_ scene:UIScene,willConnectTo session:UISceneSession,options:UIScene.ConnectionOptions) {
        guard let w=scene as? UIWindowScene else{return}
        let window=UIWindow(windowScene:w)
        window.rootViewController=Studio()
        self.window=window
        window.makeKeyAndVisible()
    }
}
private final class Logbook:@unchecked Sendable {
    private let mutex=NSLock()
    private var lines=[String]()
    func append(_ value:String) {
        mutex.lock()
        lines.append(value)
        mutex.unlock()
    }
    func snapshot()->[String] {
        mutex.lock()
        defer {mutex.unlock()}
        return lines
    }
    static func isEvent(_ line:String)->Bool {
        return ["FORGE_MEMBERS ","FORGE_INPUT ","FORGE_TOOL ","FORGE_PHASE ","FORGE_FILE ",
                "FORGE_SAVED ","SWB_OP ","SWB_CLOSURE ","SWB_REGISTRY ","SWB_PLAN_PASS ",
                "SWB_SESSION_CLOSED "].contains(where:line.hasPrefix)
    }
}
@MainActor
final class Studio:UIViewController {
    private let code=UITextView(),console=UITextView()
    private let status=UILabel(),action=UIButton(type:.system)
    private let assets=Bundle.main.bundleURL.appendingPathComponent("Native")
    private var actions=[UIButton]()
    private var busy=false
    private var attempt=0
    #if targetEnvironment(simulator)
    private var transactions=[[String]]()
    private func record(_ rows:[String],_ number:Int,_ done:Bool) throws {
        guard ProcessInfo.processInfo.arguments.contains("--orchid-audit") else {return}
        let events=["BEGIN \(number)"] + rows.filter(Logbook.isEvent) + ["END \(number) \(done ? 1:0)"]
        transactions.append(events)
        let data=try JSONSerialization.data(withJSONObject:[
            "schema":1,"pid":Int(ProcessInfo.processInfo.processIdentifier),
            "target":"sim","transactions":transactions
        ],options:[.sortedKeys])
        let base=try FileManager.default.url(for:.cachesDirectory,in:.userDomainMask,appropriateFor:nil,create:true)
        try data.write(to:base.appendingPathComponent("Forge-Audit.json"),options:.atomic)
    }
    #endif
    private var original:String { (try? String(contentsOf:assets.appendingPathComponent("Examples/Score.swift"),encoding:.utf8)) ?? "" }
    private var updated:String { (try? String(contentsOf:assets.appendingPathComponent("Updated.swift"),encoding:.utf8)) ?? "" }
    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .systemGroupedBackground
        let stack=UIStackView()
        stack.translatesAutoresizingMaskIntoConstraints=false
        view.addSubview(stack)
        stack.axis = .vertical
        stack.spacing=14
        let safe=view.safeAreaLayoutGuide
        let keyboard=view.keyboardLayoutGuide.topAnchor
        NSLayoutConstraint.activate([
            stack.topAnchor.constraint(equalTo:safe.topAnchor,constant:20),
            stack.leadingAnchor.constraint(equalTo:safe.leadingAnchor,constant:24),
            stack.trailingAnchor.constraint(equalTo:safe.trailingAnchor,constant:-24),
            stack.bottomAnchor.constraint(equalTo:keyboard,constant:-12)
        ])
        func label(_ text:String,_ style:UIFont.TextStyle,_ tint:UIColor) -> UILabel {
            let v=UILabel()
            v.font = .preferredFont(forTextStyle:style)
            v.textColor=tint
            v.text=text
            v.numberOfLines=0
            return v
        }
        let title=label("Orchard.xcodeproj",.title1,.label)
        let bar=UIStackView(arrangedSubviews:[title,action])
        bar.spacing=8
        bar.alignment = .center
        var primary=UIButton.Configuration.filled()
        primary.baseBackgroundColor = .systemIndigo
        primary.buttonSize = .large
        primary.title="构建 IPA"
        primary.image=UIImage(systemName:"play.fill")
        primary.imagePadding=10
        action.configuration=primary
        action.accessibilityIdentifier="build"
        action.addTarget(self,action:#selector(build),for:.touchUpInside)
        stack.addArrangedSubview(bar)
        let row=UIStackView()
        row.spacing=12
        row.alignment = .center
        row.addArrangedSubview(label("Score.swift",.headline,.systemIndigo))
        for (name,id) in [("原始示例","original"),("加 3","updated"),("错误示例","invalid")] {
            let button=UIButton(type:.system)
            button.accessibilityIdentifier=id
            var config=UIButton.Configuration.tinted()
            config.title=name
            config.baseBackgroundColor = .systemIndigo
            button.configuration=config
            button.addTarget(self,action:#selector(choose(_:)),for:.touchUpInside)
            row.addArrangedSubview(button)
            actions.append(button)
        }
        stack.addArrangedSubview(row)
        for (box,id) in [(code,"code"),(console,"console")] {
            box.accessibilityIdentifier=id
            box.backgroundColor = .secondarySystemGroupedBackground
            box.layer.cornerRadius=14
            box.font = .monospacedSystemFont(ofSize:id=="code" ? 17:14,weight:.regular)
            box.textContainerInset=UIEdgeInsets(top:18,left:14,bottom:18,right:14)
            box.autocapitalizationType = .none
            box.autocorrectionType = .no
            box.smartQuotesType = .no
            box.smartDashesType = .no
        }
        code.text=original
        console.text="Swift Build · 进程内服务\nModel    Score.swift → Swift.o\nViews    Window.m → Window.o\nOrchard  Mach-O LLD → IPA\n\n可改写当前示例。源码只在本次会话中保留。"
        console.isEditable=false
        stack.addArrangedSubview(code)
        status.font = .preferredFont(forTextStyle:.headline)
        status.accessibilityIdentifier="status"
        status.text="准备就绪"
        stack.addArrangedSubview(status)
        stack.addArrangedSubview(console)
        let ratio=console.heightAnchor.constraint(equalTo:code.heightAnchor,multiplier:0.77)
        ratio.priority = .defaultHigh
        ratio.isActive=true
        stack.addArrangedSubview(label("仅构建随包工程。产物保存在本机文稿目录，需另行签名安装。",.footnote,.secondaryLabel))
    }
    @objc private func choose(_ sender:UIButton) {
        guard !busy else{return}
        code.resignFirstResponder()
        switch sender.accessibilityIdentifier {
        case "original":code.text=original
        case "updated":code.text=updated
        default:code.text=updated+"\n#error(\"Orchid test error\")\n"
        }
        status.text="准备就绪"
        status.textColor = .label
    }
    @objc private func build() {
        guard !busy,let source=code.text,!source.isEmpty else{return}
        busy=true
        code.resignFirstResponder()
        code.isEditable=false
        for button in actions+[action] {button.isEnabled=false}
        status.text="正在构建"
        status.textColor = .secondaryLabel
        attempt+=1
        let number=attempt
        let journal=Logbook()
        console.text="正在读取工程…"
        NSLog("ORCHID_FORGE BEGIN %d",number)
        Task {
            var success=false
            do {
                try await Workbench.run(source:source) { line in
                    journal.append(line)
                    if Logbook.isEvent(line) {
                        NSLog("ORCHID_FORGE %@",line)
                    }
                }
                success=true
            } catch {
                journal.append("停止 · \(error)")
            }
            let rows=journal.snapshot()
            let files=rows.filter{$0.hasPrefix("FORGE_SAVED ") && $0.contains(".ipa ")}
            let name=files.first?.split(separator:" ").dropFirst().first.map(String.init)
            let done=success && name != nil
            #if targetEnvironment(simulator)
            do {try record(rows,number,done)}
            catch {status.text="记录构建步骤失败";busy=false;return}
            #endif
            console.text=rows.filter{$0.hasPrefix("FORGE_TOOL") || $0.hasPrefix("FORGE_DETAIL") ||
                $0.hasPrefix("SWB_OP") || $0.hasPrefix("SWB_BUILD_DIAGNOSTIC error") ||
                $0.hasPrefix("FORGE_PHASE") || $0.hasPrefix("停止") || $0.hasPrefix("FORGE_REJECT")}.joined(separator:"\n")
            console.setContentOffset(.zero,animated:false)
            status.text=done ? "已导出 · "+(name ?? ""):"构建失败"
            status.textColor=done ? .systemGreen:.systemRed
            code.isEditable=true
            for button in actions+[action] {button.isEnabled=true}
            busy=false
            NSLog("ORCHID_FORGE END %d %d",number,done ? 1:0)
        }
    }
}
