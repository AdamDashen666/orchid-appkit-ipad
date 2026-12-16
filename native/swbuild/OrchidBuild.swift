import UIKit
import Foundation

@main
final class BuildDelegate: UIResponder, UIApplicationDelegate {
    func application(_ application:UIApplication,configurationForConnecting session:UISceneSession,
                     options:UIScene.ConnectionOptions) -> UISceneConfiguration {
        let scene=UISceneConfiguration(name:"Orchid",sessionRole:session.role)
        scene.delegateClass=BuildScene.self
        return scene
    }
}
@objc(OrchidBuildScene)
final class BuildScene:UIResponder,UIWindowSceneDelegate {
    var window:UIWindow?
    func scene(_ scene:UIScene,willConnectTo session:UISceneSession,options connection:UIScene.ConnectionOptions) {
        guard let scene=scene as? UIWindowScene else {return}
        let box=UIWindow(windowScene:scene)
        box.rootViewController=BuildView()
        box.makeKeyAndVisible()
        window=box
    }
}

// All persisted reports come from this application. Omit paths and raw diagnostics.
private struct Report:Codable {
    let schema:Int
    let environment:String
    let system:String
    let platform:Int
    let recorded:[String]
    let passed:Bool
    let attempt:Int
}
private final class Journal:@unchecked Sendable {
    private let mutex=NSLock()
    private var steps=[String]()
    func append(_ line:String) {
        mutex.lock()
        defer{mutex.unlock()}
        steps.append(line)
    }
    func read() -> [String] {
        mutex.lock()
        defer{mutex.unlock()}
        return steps
    }
}

@MainActor
private final class BuildView:UIViewController {
    let start=UIButton(type:.system)
    let status=UILabel()
    let lines=UITextView()
    let notice=UILabel()
    var attempt=0
    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .systemGroupedBackground
        let column=UIStackView()
        column.axis = .vertical
        column.spacing=18
        column.translatesAutoresizingMaskIntoConstraints=false
        view.addSubview(column)
        let guides=view.safeAreaLayoutGuide
        let width=column.widthAnchor.constraint(equalTo:guides.widthAnchor,constant:-64)
        width.priority = .defaultHigh
        NSLayoutConstraint.activate([
            column.topAnchor.constraint(equalTo:guides.topAnchor,constant:32),
            column.bottomAnchor.constraint(equalTo:guides.bottomAnchor,constant:-26),
            column.centerXAnchor.constraint(equalTo:guides.centerXAnchor),width,
            column.widthAnchor.constraint(lessThanOrEqualToConstant:800)
        ])
        func label(_ value:String,_ font:UIFont.TextStyle,_ color:UIColor) -> UILabel {
            let l=UILabel()
            l.text=value
            l.font = .preferredFont(forTextStyle:font)
            l.adjustsFontForContentSizeCategory=true
            l.numberOfLines=0
            l.textColor=color
            column.addArrangedSubview(l)
            return l
        }
        _=label("ORCHID    /    Swift Build",.headline,.systemIndigo)
        _=label("本机构建实验",.largeTitle,.label)
        _=label("从工程模型创建工作区，核对依赖，生成构建描述并运行聚合目标。这个实验不包含 Apple Xcode 或 iOS SDK。",.body,.secondaryLabel)
        let header=UIStackView(arrangedSubviews:[status,start])
        header.alignment = .center
        header.spacing=12
        column.addArrangedSubview(header)
        status.font = .preferredFont(forTextStyle:.headline)
        status.accessibilityIdentifier="stage"
        status.numberOfLines=0
        status.text="准备就绪"
        var config=UIButton.Configuration.filled()
        config.image=UIImage(systemName:"play.fill")
        config.imagePadding=10
        config.title="运行验证"
        config.buttonSize = .large
        config.baseBackgroundColor = .systemIndigo
        start.configuration=config
        start.accessibilityIdentifier="plan"
        start.addTarget(self,action:#selector(begin),for:.touchUpInside)
        lines.backgroundColor = .secondarySystemGroupedBackground
        lines.layer.cornerRadius=16
        lines.textColor = .label
        lines.font = .monospacedSystemFont(ofSize:15,weight:.regular)
        lines.textContainerInset=UIEdgeInsets(top:20,left:16,bottom:20,right:16)
        lines.isEditable=false
        lines.accessibilityIdentifier="steps"
        lines.text="Expedition.xcworkspace\n  └─ Orchard.xcodeproj\n       ├─ Model → Views → Orchard\n       └─ Unused\n\n预期依赖闭包包含前三个目标。"
        column.addArrangedSubview(lines)
        notice.text="记录将保存在本机文稿目录的 Orchid-build.json"
        notice.font = .preferredFont(forTextStyle:.footnote)
        notice.textColor = .secondaryLabel
        notice.numberOfLines=0
        column.addArrangedSubview(notice)
        notice.setContentCompressionResistancePriority(.required,for:.vertical)
    }
    @objc private func begin() {
        guard start.isEnabled else{return}
        attempt += 1
        start.isEnabled=false
        status.text="运行中"
        lines.text=""
        let journal=Journal()
        Task {
            var ok=false
            do {
                try await Workbench.run { [weak self] line in
                    journal.append(line)
                    NSLog("ORCHID_SWB %@",line)
                    Task { @MainActor [weak self] in
                        guard let self,!self.start.isEnabled else{return}
                        self.lines.text=journal.read().joined(separator:"\n")
                    }
                }
                ok=true
            } catch {
                journal.append("SWB_FAILURE \(String(describing:error).prefix(240))")
                NSLog("ORCHID_SWB failed %@",String(describing:error))
            }
            let all=journal.read()
            lines.text=all.joined(separator:"\n")
            let safe=all.filter { row in
                !row.contains("/") && !row.contains("DIAGNOSTIC") && !row.hasPrefix("SWB_FAILURE") && !row.hasPrefix("SWB_TASK ")
            }
            let report=Report(schema:1,environment:Workbench.environment,system:UIDevice.current.systemVersion,
                platform:Workbench.environment=="sim" ? 7:2,recorded:safe,passed:ok,attempt:attempt)
            do {
                let docs=try FileManager.default.url(for:.documentDirectory,in:.userDomainMask,appropriateFor:nil,create:true)
                let encoder=JSONEncoder()
                encoder.outputFormatting=[.prettyPrinted,.sortedKeys]
                try encoder.encode(report).write(to:docs.appendingPathComponent("Orchid-build.json"),options:.atomic)
                status.text=ok ? "验证通过 · \(attempt)" : "验证未通过"
                notice.text="已写入 Orchid-build.json。报告只保留阶段和系统版本。"
            } catch {
                status.text="报告写入失败"
            }
            start.isEnabled=true
        }
    }
}
