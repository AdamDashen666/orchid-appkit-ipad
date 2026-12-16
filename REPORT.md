# 在 iPadOS 本地运行 Xcode 的实验记录

## 结论

原版 Apple Xcode 尚未在 iPadOS 上启动。已在 Apple Silicon Mac 上通过真实 IDE 窗口与菜单构建，并在 iPad 模拟器上提交未改动的 Xcode.app 做安装对照。安装器拒绝内置扩展，未观察到 IDE 窗口。独立的 Orchid 使用同一套 Mac 主程序指令、UIKit 兼容框架和开源编译器，在模拟器完成了编辑、编译、运行 WASI 和导出原生 IPA 的交互测试。NB 助手、Apple 信任链和物理 M4 均待验证。

实验保留 Apple 的签名与平台限制。没有制作 Apple Xcode 的重签包，没有修改系统、固件、设备安全设置或 Apple SDK。可查阅 [Apple 的 Xcode 与 SDK 协议](https://www.apple.com/legal/sla/docs/xcode.pdf)，本次读取的 EA2002 版本首页及第 2.7 节涉及 macOS 执行环境、修改和再分发，条款含例外。项目仅公开自写代码、符合许可的开源材料、构建流程和可复核的测试方法。

## 直接安装和启动的证据

用五份预装、未修改的 Xcode.app 做测试。每次新建 11 英寸 M4 模拟器，先验证转换后的 MacProbe，再测试未转换的自写桌面客户端，最后用 simctl 安装 Xcode 并独立发出启动请求。测试前后主机 Xcode 可执行文件的 SHA-256 一致。运行编号为 [49709293969](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49709293969)、[49711557322](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49711557322) 和 [49711564832](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49711564832)。

| Xcode | 模拟器系统 | 未转 MacProbe 的安装 / 启动 | Xcode 安装 / 启动 | Xcode 包容器与可执行文件 |
|---|---|---|---|---|
| 16.4 | 26.2 | 0 / 0，未持续运行 | 1 / 1 | 有目录，两个位置都无主程序 |
| 26.3 | 26.2 | 0 / 0，未持续运行 | 1 / 1 | 有目录，两个位置都无主程序 |
| 26.6 | 26.5 | 0 / 0，未持续运行 | 1 / 1 | 有目录，两个位置都无主程序 |
| 27.1 | 27.2 | 4 / 1，平台不匹配 | 1 / 1 | 容器查询失败 |
| 27.2 | 27.2 | 4 / 1，平台不匹配 | 1 / 1 | 容器查询失败 |

数字为正常安装与启动命令的退出码。五个转换后的 MacProbe 均安装成功，启动后在约 1、6、12 秒采样到同名进程，并收到 APPKIT_WINDOW_READY 回调。前三个未经转换的桌面程序得到进程号，但三次采样均未见同名进程，也没有窗口回调。27.2 模拟器明确报告 macOS arm64 与 iOS Simulator 平台不匹配。

五版 Xcode 均被 DVTFeedbackReportingDiagnosticExtension.appex 阻断。其标识符以 com.apple.dt.DVTFeedbackReporting 开头，安装器要求 com.apple.dt.Xcode. 前缀。随后每次启动都返回 NotFound，FrontBoard 未识别该应用，没有取得 Xcode 进程号。检查位置为包根目录和 Contents/MacOS。记录只能说明安装器拒绝了这些未改动的 Mac 包，没有进入 Xcode 启动代码。

[自写扩展对照 49709301363](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49709301363) 中，每对应用及扩展各自的代码段哈希相同，除扩展标识符和相应签名外保持相同输入。26.2、26.5、27.2 上错误前缀均返回安装 2、启动 4。正确前缀均返回 0、0，进程持续至最后一次采样且收到窗口回调。五版 Xcode 各有三个顶层扩展，全部不满足此前缀。即便改变前缀，也无法由这个实验推断桌面依赖、签名和平台能通过后续检查。

首轮 49705696962 把安装状态与容器查询误当成必然一致。在 26.2 上证据否定了该假设，后续逐项记录。另一轮 49707489729 误放日志重定向参数，已弃用。host/verify_install.py 逐项核对修正后的 15 份安装记录、5 份扩展清单、3 组自写正反对照。host/test_install.py 仅篡改内存副本以验证检查器。

## 同一份客户端的 7 组条件

[运行 49713942560](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49713942560) 使用 26.5 系统、M4 11 英寸模拟器。7 组 MacProbe 的 ARM64 代码段 SHA-256 相同，包内 AppKitShim 的文件哈希也相同。是否实际引用该框架由加载命令决定。每次安装前清理上一个自写测试包。

| 条件 | 安装 / 启动 | 后续观察 |
|---|---|---|
| 完整转换 | 0 / 0 | 三次进程采样均存在。收到窗口回调，重新启动做三次 UI 点击，屏幕和 probe.txt 均显示 3 |
| Mac 目录、Mac 元数据与 Mac 主程序 | 0 / 0 | 三轮采样均无同名进程，报告 EXC_CRASH / SIGNAL 6 |
| 平铺目录，保留 Mac 元数据与主程序 | 0 / 0 | 同样退出并有对应 PID 的崩溃记录 |
| 平铺目录，改用 iOS 元数据，保留 Mac 主程序 | 0 / 0 | 同样退出并有对应 PID 的崩溃记录 |
| 再将主程序平台改为 iOS Simulator | 0 / 1 | dyld 找不到带 Versions/C 的 AppKit 路径 |
| 同时去掉所有框架的 Versions 路径 | 0 / 1 | dyld 仍然找不到 AppKit |
| 使用兼容框架路径，主程序保留 Mac 平台 | 0 / 1 | dyld 未加载 @rpath/AppKitShim.framework/AppKitShim |

这些观察来自自写小程序。报告中的脚本使用同一个 App ID，逐组核对目录、平台、加载路径及哈希。结果不能外推为所有 Mac 应用或物理 iPad 的行为。

[27.2 对照 49716333120](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49716333120) 再次通过完整转换及三次点击。保留 Mac 平台的四组在安装阶段返回 4，后续启动为 1。只改平台和框架路径规范化两组均能安装，启动返回 3，分别缺带版本与不带版本的 AppKit。26.2 的两次早期实验（49716326156、49717640256）分别在设备列表查询和第一个正对照启动时遇到超时，均未计入有效观测。

## 自写主程序、界面归档和异步确认

[49715349157](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49715349157) 的 Studio Sheets 主程序与五个原版主程序在 AppKit 上的直接导入集合相同。它使用自己编写的主类、StudioKit 框架和编译出的菜单资源。Mac 窗口经历取消和打开，27.2 的模拟器还通过第三次取消保留正文。缺少异步弹窗及主类不符的两个变体在预期位置停止。离线检查比较了三种平台与错误配置中的主程序、StudioKit 代码段。这只是主程序与 AppKit 的三项直接引用对照，未实现原版 IDEKit。

## 从名称清单到真实链接

[49717425446](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49717425446) 从 Xcode 16.4 和 26.3 的主程序与 IDEKit 读取 333 个不同的强 AppKit 引用。在 18.5 的设备及模拟器 SDK 分别编译地址表，直接使用 Foundation 与 UIKit 均能解析 25 个，加上自写兼容框架后能解析 99 个。26.2 的模拟器实际加载这组地址，用 dladdr 观察到 76 个由 AppKitShim 提供，23 个由 UIFoundation 提供。未调用这些入口。第一轮 49716012512 有 5 个 Swift 名称被链接器转成可读格式，现通过切分和单独链接复核。host/verify_named.py 会交叉检查原始名称、链接器日志、导出清单和提供者。静态转发、真实链接与方法行为需要分别检查。

[26.2 的有效对照 49720368647](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49720368647) 在改进查询和首次画面确认后完成。七组结果与 26.5 一致。三版合计 21 组，只有完整转换的三组同时产生窗口和三次经应用自身确认的点击。Studio Sheets 在 [26.2](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49721474546) 也通过三次交互。

| Xcode | 本组链接 SDK | IDEKit 强 AppKit 名称 | 系统解析 | 加兼容层后解析 | 未解析 |
|---|---|---:|---:|---:|---:|
| 16.4 | 18.5 | 329 | 25 | 98 | 231 |
| 26.3 | 18.5 | 326 | 25 | 98 | 228 |
| 26.6 | 26.5 | 326 | 25 | 98 | 228 |
| 27.1 | 27.1 | 331 | 26 | 99 | 232 |
| 27.2 | 27.1 | 328 | 26 | 99 | 229 |

追加 [49720375678](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49720375678) 和 [49721287620](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49721287620)。每台主机用当前默认 SDK 测同机所有样本。上表只计算各自 IDEKit，不包含弱引用和单独主程序。表内两种目标的数量相同。对照程序把每台主机上两个入口映像的名称去重，故与表内单行数量不同。27.2 模拟器的地址来自 76 个 AppKitShim 名称和 24 个 UIFoundation 名称。

## 交给模拟器命令环境后，原版 Xcode 实际运行在哪里

[49722561301](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49722561301) 逐版在托管 Mac 上执行预装 Xcode 的原始入口，使用系统自带的 simctl spawn。这里与安装完整应用是独立的两项试验。安装失败的版本没有因此注册为 iPad App。每次都核对主程序调用前后的文件摘要，并与安装实验里同一版本的样本比对。

- 同一份 Foundation 程序分别编译成 Mac 和 iOS Simulator 目标。两者都能看到模拟器环境变量。只有移动目标报告对应的 iOS 版本及模拟器运行时中的 Foundation。桌面目标报告宿主系统，并使用桌面框架。
- Xcode 16.4、26.3、26.6、27.1 和 27.2 均观察到原路径匹配的进程和 Xcode、IDEKit、DVTFoundation 映像。五个进程均以 134 结束，信号 6。未观察到启动完成或可见桌面窗口。宿主日志有断言，模拟器里对应 PID 的日志事件均为 0。首轮四版取得匹配 PID 的崩溃报告，16.4 当时缺失。后续窗口对照补齐五版。
- [窗口对照 49726649761](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49726649761) 的 macos-15、macos-26 作业及 [补测 49730380158](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49730380158) 中，自写 Mac AppKit 程序在同一命令环境可显示宿主窗口并正常退出。五份桌面 Xcode 的崩溃栈均可与进程号对应，记录了宿主 AppKit、NSApplicationMain、sharedApplication、NSMenu 及 abort。未获得足以确定具体 XPC 服务或断言原因的错误详情。xcode-27 第一次窗口对照超时，保留在失败记录中。
- `host/verify_entry.py` 校验样本哈希、两类对照、进程采样、日志、截屏及已找到的报告。即使看到进程号、桌面窗口或框架映像，也不能据此认定原版 IDE 已在 iPadOS 中运行。

## 原版启动文件的只读预检

[49725882938](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49725882938)、[49723499776](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49723499776) 和 [49725890246](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49725890246) 对五版原始程序各取 7 个文件，涵盖 Xcode、IDEKit、IDEFoundation、DVTKit、DVTFoundation 以及两个 DVTSystemPrerequisites 库。两个用不同 SDK 编译的进程各自调用 dlopen_preflight，同步核对文件可读性、预检前后映像状态以及文件摘要。没有执行原始库的初始化函数。

| 目标 | 可读样本 | Mac 预检通过 | 模拟器预检通过 | 同一工具对自写跨平台对照库的回应 |
|---|---:|---:|---:|---|
| 16.4、26.3，模拟器 26.2 | 14 | 14 | 0 | 不通过 |
| 26.6，模拟器 26.5 | 7 | 7 | 0 | 不通过 |
| 27.1、27.2，模拟器 27.2 | 14 | 14 | 10 | 通过 |

所有环境都拒绝不存在的对照文件。27.2 的预检对照不能区分两个不同平台的 ARM64 测试库，不能由 10 次肯定答复推断完整加载或启动。未通过的四项只有 arm64e 切片，错误字符串中出现路径不存在，但文件读取实际成功。架构、路径与系统策略需分别看待。

## 主程序导入名称全部可解时还有什么障碍

[49722568057](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49722568057)、[49719825043](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49719825043)、[49722574431](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49722574431) 逐项查询完整的主程序强导入名称。分别让设备及模拟器链接器生成自己的地址表，以模拟器进程确认真实提供方。未调用或转发这些名称指向的桌面实现。

| Xcode | 主程序强导入名称 | 原始 SDK 可解 | 加兼容层后 | IDEKit 强 AppKit 引用仍缺 |
|---|---:|---:|---:|---:|
| 16.4 | 39 | 35 | 38 | 231 |
| 26.3 | 32 | 29 | 32 | 228 |
| 26.6 | 32 | 29 | 32 | 228 |
| 27.1 | 32 | 29 | 32 | 232 |
| 27.2 | 36 | 33 | 36 | 229 |

16.4 还缺 SMAppService。另四版的主程序直接引用在自写链接实验中全部找到同名地址，仍找不到主类 IDEApplication。该主类由 IDEKit 提供，启动器还要读取归档、派发消息、创建文档并连接构建、索引和调试服务。即使每个导入名称有地址，也要分别验证实现、ABI、签名、权限和行为。

## 运行时读取自写 Mac 菜单

[49725868025](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49725868025)、[49722838090](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49722838090)、[49725875659](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49725875659) 使用自写的 AppKit 主程序、StudioKit 和 MainMenu.nib。每一套均在 Mac、iOS Simulator 和 iPhoneOS 产品内对照两段机器码。移动产品直接包含编译出的 NIBArchive，运行时只读取这份资源的白名单连接，没有预先转换的菜单 plist。缺弹窗、主类错误和菜单动作损坏均产生相应失败。三套模拟器实际点击取消、打开、再取消，验证最后正文保留。解析器不具备完整 AppKit 的对象解档能力。

## 自写 AppKit 入口如何复现中止

[49739951932](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49739951932) 和 [49737793699](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49737793699) 使用完全相同的自写桌面主程序，分别在主机、模拟器命令环境中观察六种布局。两套主机上普通执行都成功。命令环境中的独立可执行文件能显示宿主窗口，最小包、有菜单的包均进入 main，但未等到 sharedApplication 返回。另三组在调用 NSApplicationMain 后退出 134，最后一组在此之前确实加载了自写框架。没有匹配这组自写程序 PID 的崩溃报告，不能断定它们和原版 Xcode 因同一原因退出。

[49739943443](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49739943443) 在 26.5 模拟器的命令环境中追加了十二组条件。主机全部成功，命令环境仅独立可执行文件成功。即使保留相同的可执行文件字节，使用无 Info.plist 的 Contents/MacOS 目录也在 main 后退出 134。有无 .app 后缀、标识符、主类、临时整包签名、平铺结构的结果详见 host/verify_packages.py。独立文件最先运行，需单独排查顺序的影响。该测试没有安装任何桌面 App 到 iPadOS。

## 五版启动依赖逐一预检

从 Xcode 主程序和 IDEKit 两处开始，递归跟踪强依赖。以版本和包内路径为一项，五份样本共有 377 项。对每个未匹配系统路径分别检查原路径和去掉框架版本目录的路径，另得 396 项。工作流 [49726911504](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49726911504) 取 macos-15、macos-26 两个成功作业，xcode-27 首次对照不符合原预期，查明预检语义后用 [49728827197](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49728827197) 补齐。每项保留路径类别、目标平台、输入摘要和预检前后映像状态。

| Xcode | 包内项 | Mac 通过 | 模拟器通过 | 未匹配系统路径数 | 原路径通过 | 去版本后通过 |
|---|---:|---:|---:|---:|---:|---:|
| 16.4 | 73 | 73 | 0 | 39 | 1 | 15 |
| 26.3 | 72 | 72 | 0 | 39 | 1 | 17 |
| 26.6 | 76 | 76 | 0 | 40 | 1 | 16 |
| 27.1 | 78 | 78 | 76 | 40 | 1 | 17 |
| 27.2 | 78 | 78 | 76 | 40 | 1 | 17 |

前三版中，模拟器有 217 项报平台不匹配、4 项报架构问题。后两版的 152 次肯定答复必须结合下面的真实加载对照理解。26.3 起的四份样本中，DVTSystemPrerequisites 和 DVTSystemPrerequisitesUI 仅有 arm64e 样本，不能与普通 arm64 一并处理。

35 个共同未匹配路径中有 34 个原路径在所有模拟器环境都预检失败。移除框架的 Versions 子路径后仍有 20 个全部失败，其中包括 AppKit、Cocoa、ApplicationServices、QuickLookUI、ViewBridge、PackageKit 和 libdtrace。修改路径没有提供缺失的 API、类、实现或后台服务。离线复核见 Evidence/Preflight/observations-graph.csv，kind 为 flat 时 path 列保留原路径供对照。

## 预检的肯定答复能否预测执行

[49733367782](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49733367782)、[49730899792](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49730899792) 和 [49732455027](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49732455027) 只加载自写库。使用 C、Foundation、AppKit 或 UIKit 分别生成桌面和模拟器版本，另设缺文件对照。每个测试独立进程运行，执行的函数要由 dladdr 指向预定的文件，读取平台编号，并把 41 计算成 42。

| 模拟器系统 | Mac 和模拟器合计试验 | 原生目标执行返回 42 | 错平台实际拒绝 | 其中预检通过 | 缺文件拒绝 |
|---|---:|---:|---:|---:|---:|
| 26.2 | 14 | 6 | 6 | 0 | 2 |
| 26.5 | 14 | 6 | 6 | 0 | 2 |
| 27.2 | 14 | 6 | 6 | 6 | 2 |

在最后一组，预检通过的六份跨平台自写库，dlopen 均以平台错误拒绝。每份分别记录，见 Evidence/Own/results.csv。我们没有在这个实验中实际加载 Apple 私有框架，也无法用自写库的拒绝原因替代 Apple 框架未来的报错。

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

## 加入 Cocoa 绑定后的复核

Studio Inspector 在 Studio Text 上增加子类化分段控件、NSArrayController 的过滤和排序，以及 KVO 驱动的值、可见性、可用性和标题绑定。两版模拟器均通过 4 → 2 → 2 → 4 的文件筛选、复位、富文本编辑、撤销重做与旋转。两套设备兼容框架的名称列表完全相同。这个实验直接引用 54 个 AppKit 名称，包含 25 个转发给 UIKit 的公共名称。

| Xcode | Inspector 对 IDEKit 直接引用的未匹配数量 | 递归强 AppKit 引用仍未匹配 |
|---|---:|---:|
| 16.4 | 231 | 463 |
| 26.3 | 229 | 457 |
| 26.6 | 229 | 458 |
| 27.1 | 235 | 433 |
| 27.2 | 232 | 428 |

按五版差集取交集，IDEKit 直接引用仍共同缺 215 个名称，递归强 AppKit 引用仍共同缺 405 个，其中 400 个在 SDK 索引中没有其他提供者。NSApplicationMain、NSApplication、NSAlert 这三个主程序直接引用均有同名导出。原始参考实现的同步提示框只记录日志并返回首选项，说明符号解析和可交互行为必须分别测试。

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
