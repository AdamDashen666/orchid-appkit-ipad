# 在 iPadOS 本地运行 Xcode 的实验记录

## 结论

原版 Apple Xcode 尚未在 iPadOS 上启动。已在 Apple Silicon Mac 上通过真实 IDE 窗口与菜单构建，并在 iPad 模拟器上提交未改动的 Xcode.app 做安装对照。安装器拒绝内置扩展，未观察到 IDE 窗口。独立的 Orchid 使用同一套 Mac 主程序指令、UIKit 兼容框架和开源编译器，在模拟器完成了编辑、编译、运行 WASI 和导出原生 IPA 的交互测试。NB 助手、Apple 信任链和物理 M4 均待验证。

实验保留 Apple 的签名与平台限制。没有制作 Apple Xcode 的重签包，没有修改系统、固件、设备安全设置或 Apple SDK。可查阅 [Apple 的 Xcode 与 SDK 协议](https://www.apple.com/legal/sla/docs/xcode.pdf)，本次读取的 EA2002 版本首页及第 2.7 节涉及 macOS 执行环境、修改和再分发，条款含例外。项目仅公开自写代码、符合许可的开源材料、构建流程和可复核的测试方法。

## 直接安装和启动的证据

在全新模拟器中，先由已转换的 MacProbe 安装、启动并写出 AppKit 窗口回调。接着测试自写的未转换桌面程序和预装的原版 Xcode。脚本只调用系统提供的安装和启动命令，比较测试前后 Mac 主程序哈希，不输出 Apple 程序。工作流 id **49705696962** 的首次原始记录包括以下现象。

| 测试环境 | 原版 Xcode.app | 未转换的 MacProbe |
|---|---|---|
| M4 11 英寸，26.2 | Xcode 16.4 安装返回 1，容器查询曾返回 0 | 安装和启动命令得到进程号，未验证窗口 |
| M4 11 英寸，27.2 | Xcode 27.1 安装返回 1，容器查询失败 | 安装返回 4，系统明确指出 macOS arm64 与 iOS Simulator 平台不匹配 |

两次 Xcode 安装的首个错误都指向 DVTFeedbackReportingDiagnosticExtension.appex。扩展标识符以 com.apple.dt.DVTFeedbackReporting 开头，安装器预期 com.apple.dt.Xcode. 前缀。首次的 26.2 作业把安装状态和容器查询预期为完全一致，因此在记录这一差异后失败。**文件夹存在、命令返回进程号和窗口出现要分别验证。** 此后的日志重定向试验有一版传参错误，结果弃用。详见 host/install.py、host/extensions.py 及相应的原始记录。

这个安装错误仅是当前观测到的第一关。保留平台标记而只重签不会提供桌面框架，修复自写扩展的标识符也不能证明原版 IDE 可启动。

## 五版对照

| Xcode | 设备 SDK | 桌面抽样映像 | 主程序权限键数 | IDEKit 的 AppKit 名称 | Studio Text 未匹配 | 递归映像 | 未匹配绝对路径 | 缺少的外部库与符号配对 | 强 AppKit 名称未匹配 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 16.4 | 18.5 | 369 | 50 | 329 | 246 | 73 | 39 | 936 | 478 |
| 26.3 | 26.2 | 407 | 56 | 327 | 244 | 72 | 39 | 931 | 472 |
| 26.6 | 26.5 | 421 | 58 | 327 | 244 | 76 | 40 | 936 | 473 |
| 27.1 | 27.1 | 441 | 60 | 333 | 250 | 78 | 40 | 942 | 448 |
| 27.2 | 27.2 | 441 | 61 | 330 | 247 | 78 | 40 | 927 | 443 |

1. 桌面扫描在每版的主程序、顶层框架及插件目录读取元数据。合计 2,079 个映像，记录的扫描错误为 0。五版的主类均为 IDEApplication，导出者均为 IDEKit，主界面资源名为 MainMenu。权限记录只保留键名。键数不等于运行所需的独立授权数。
2. 中间的 IDEKit 计数只针对该映像直接引用的 AppKit 名称，包含弱导入。Studio Text 导出后，五版仍共同缺 230 个名称。早期的候选依赖图仅在顶层扫描结果里按名称寻找依赖，曾留下 7 个未解的相对路径。
3. 递归扫描以主程序和 IDEKit 为入口，按真实文件及首条父链解析 @rpath、@executable_path、@loader_path 和符号链接，检查 SDK 存根和重导出。五版后续扫描的相对路径均解析到文件。强链接路径仍有 35 个共同绝对路径未命中 SDK 索引。26.3 起每版均遇到两个只有 arm64e 可用的依赖，分别为 DVTSystemPrerequisites 与 DVTSystemPrerequisitesUI。
4. 最后两列口径不同。倒数第二列是所有外部库去重后的缺失配对，末列是递归范围内强 AppKit 引用与 Studio Text 单一兼容层的差集。五版共有 420 个未匹配强名称，其中 415 个在 SDK 索引中也没有其他提供者。名称重叠，不能将各列相加或换算成移植百分比。
5. 这些数值来自静态索引。未穷举动态加载、Objective-C 消息、共享缓存、签名策略和所有可能的父链。缺少 SDK 路径不能证明真机绝对没有对应映像，匹配名称也不能证明 ABI 与运行行为相同。Orchid 的兼容层是单独构建的，不能套用 Studio Text 的导出数量。

## 运行时障碍和实际对照

- **AppKit 和私有框架**。在五套 iPhoneOS SDK 的 Swift 与 Objective-C 源码检查中，AppKit 均不可用。Swift 还找不到 ServiceManagement。真正的 iOS 链接测试无法解析 NSApplicationMain、NSApplication、NSAlert、SMAppService 或 IDEApplication。强依赖 ServiceManagement 的自写负对照确实被 dyld 拒绝。用于诊断的替代对象只返回空值，没有注册服务的能力。
- **界面加载**。主程序能找到入口并不充分。StudioEntry 对照动态装载独立的 StudioKit，选择自写主类并收到窗口回调。StudioDocument 先复现 NSDocumentController 缺失，再验证同一文档只开一个实例。StudioMenu 仅解析实验自有的菜单资源与两个动作。没有通用 Xcode nib、插件和全部编辑器语义。
- **Swift 和文本**。缺少 AppKit 的 IndexPath 扩展时，Studio Swift 在装载时失败。补入对应初始化器、item 和 section 后，搜索和选文件的测试通过。Studio Text 的 43 个 AppKit 导入均能按名匹配，25 个公共符号转发至 UIKit。自定义 NSTextStorage、NSLayoutManager 子类通过 Unicode、下划线 RTF 往返及撤销重做。测试文本字形数量在两端从 44 变为 51，布局高度分别为 84.0 与 88.4，仍有排版差异。
- **Metal**。模拟器可以读取以 Mac 平台编译的库，但创建渲染管线时报目标平台不兼容。按模拟器编译的着色器通过管线创建。试装的 Metal-iPad 使用设备平台产物，真机 GPU 待验。
- **子进程、IPC 和沙盒**。桌面构建实际观察到 SWBBuildService、SourceKitService 与 swift-frontend。五版 iOS SDK 都拒绝 Swift Process 和 Objective-C NSTask 类型。底层 NSTask 名称可直接链接，NSXPCConnection 和 posix_spawn 可通过测试声明。这不证明普通应用有启动桌面工具、注册服务或调试其他进程的权限。实验未在 iPad 上探测进程创建。Orchid 将编译器放在同一应用内，原生产物需另签名并安装，WASI 由本机 WebKit 执行。
- **权限和重签**。交付主程序及嵌套框架未申请额外私有能力，不复制 Apple 桌面 entitlements。自写工具比较 XML、DER、签名槽、代码页、加载路径、资源、描述文件字段和签名者一致性。一次性测试证书只能复核数据结构。不能由此推断苹果是否信任签名、设备是否获准、证书是否吊销，或真实重签服务是否改写程序。

## 真正的 Mac IDE 对照

五版未改动的 Xcode 在不同的 Apple Silicon 托管 Mac 上打开 TrailStats.xcodeproj。辅助功能接口确认文件和插入点从 main.swift 第 2 行切换到 Distance.swift 第 2 行，再回到 main.swift 第 1 行。测试先确认 Debug 输出不存在，按下 Product 菜单中的 Build，执行新产物，随后另行调用 xcodebuild 构建 Release。两种路径在五版都输出 **Total: 42 km**。首次 26.3 检查切换太快，遗漏第一步，后来改为逐次确认编辑器状态后重测通过。

这证明 Mac 上的原版 IDE 构建流程正常。模拟器运行的是独立编译的模拟器程序。三者还需要和设备版的静态检查、NB 重签和真实 iPad 安装分别记账。

## 上游实际范围

本次固定 [zorrobyte/macos-on-ios-public](https://github.com/zorrobyte/macos-on-ios-public/tree/c2562a333d4de4c08da4ceb4a4f1485bddb84e04) 的 36 个文件，3,685 行。核对全部状态的 Issues API 时返回空集合，包含该接口同时列出的 PR。上游 README 的成功案例是 M5 设备上的示例以及专门适配的游戏。它没有给出 Xcode 或物理 M4 上运行 IDE 的证据。

| 源码范围 | 实际作用 |
|---|---|
| README、AGENTS、LICENSE、游戏说明与启动脚本 | 运行边界、地址空间与轮询适配、资产布局和授权要求 |
| probe、两个 plist 和构建脚本 | 编译 AppKit 与 Metal、改写平台、签名、安装和启动。原版脚本要求开发者签名变量 |
| convert_app.py、gap.py、macho.py、macinfo.m | 展平包结构、切片与加载命令、LINKEDIT 对齐、SDK 存根索引、符号转发和通用空实现 |
| AppKit、Flat、RuntimeHooks、Stats | 单根视图、生命周期、输入、路径与渲染适配、统计和委托查找，未实现完整桌面视图归档 |
| CoreGraphics、IOKit、Metal、Security、libcurl、libswiftCore | 显示设备、GPU、有限通知和查询、电源及网络占位、单个 Swift 版本检查函数 |
| libSystem、Reservations | 容器路径、大小写、日志和特定应用的内存预留适配 |
| 签名、安装、LLDB、smoke 和回归脚本 | 原版依赖 Xcode、XcodeGen、开发签名、devicectl 和已连接设备。按帧率验收的游戏测试不适用于 IDE |

在 Windows 本机检测到 Windows 11 Pro。当时 wsl.exe 报告未安装，未发现已注册的 Linux 发行版、Xcode.xip 或可直接使用的完整 Apple SDK，未改动代理或另装 WSL。Windows 使用 Python 处理和复算实际 Mach-O，使用开源 Swift、Clang 和 Mach-O LLD 编译四个小应用。完整编辑器和 Apple SDK 对照在托管 Mac 上完成。
