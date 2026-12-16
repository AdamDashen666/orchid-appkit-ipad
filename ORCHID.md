# Orchid 的本机试装与构建

Orchid 是本项目独立开发的编辑器。桌面主程序使用 AppKit 编译，再转换为适配 iPad 的 ARM64 程序。编辑时不需要连接 Mac。项目不包含 Apple Xcode、可分发的 Apple SDK、签名身份或个人描述文件。

## 先验证安装

1. 只用自己的有效开发签名和包含目标设备的描述文件。先备份文稿及原始 IPA，重签结果另存。先试 MacProbe-resign.ipa，点屏幕应改变计数和颜色。它验证简化的 AppKit 窗口和触摸路径。
2. 再签 Orchid-resign.ipa。保留 Frameworks/AppKitShim.framework 和 Frameworks/OrcCC.framework，先签嵌套框架，再签外层应用。主应用和所有内嵌代码应使用一致的身份，描述文件的 App ID 要匹配主程序最终标识符。框架无需主程序的权限及描述文件。默认标识符为 org.localtest.orchideditor，不同版本可能覆盖同一 App 的文稿。
3. 设备版标记 iPadOS 17.0 起，实际可运行版本需试装。开发者模式只按 Apple 官方提示操作。无需添加私有权限、JIT、注入插件、内存扩展或未验证的根证书。本项目未实际操作 NB 助手，无法确认其不同版本的按钮和重签行为。
4. 正常完成签名和安装校验后，可断网验证编辑与编译。只打开可信工程。原生编译器和操作文稿的编辑器共享应用容器，编译器错误有可能导致编辑器进程退出。先保存，再打包。

## 试用顺序

| 打开的内容 | 操作 | 预期结果 |
|---|---|---|
| Trails.swift | 语法、运行 | 语法通过，控制台列出 Cedar Ridge 和 Silver Lake |
| Sample/main.swift | 运行 | 共同编译 Math.swift，读取 stdin.txt，显示 Square: 81 |
| Sample/main.swift | 工具内选择跳到定义，再选结果 | 打开 Math.swift 第 1 行 |
| TrailStats/TrailStats.xcodeproj | 运行，导出两次 | 输出 Total: 42 km，生成两个不覆盖的 wasm |
| JSON.swift | 运行 | Foundation 子集解码得到 16 |
| Check.swift | 工具中选择运行测试 | Swift Testing 的 total() 通过 |
| 新建 iPad 原生示例 | 打包 | 生成 Orchard-01.ipa，需另行签名安装 |
| 新建多文件 iPad 工程 | 选择 Pulse.xcodeproj，再打包 | 识别 4 个成员、忽略排除项，导出 Pulse-01.ipa |

0.12 分支在工具菜单增加工作区示例。选择 Expedition.xcworkspace 后点「选工程」，从下方菜单进入 TrailStats 或 Orchard。可从「工具」返回工作区。0.11.2 不含这个入口。实际通过测试的构建见 [测试记录](EDITOR-RESULTS.md)。

## 重签前后对照

Windows 或 macOS 使用 Python 3.10 及以上。在源码根目录运行下列命令。如用本地交付目录的工具，则把 scripts 改为 Tools。重签后需要 OpenSSL，脚本也会尝试 Git for Windows 自带的版本。

~~~powershell
python -B -X utf8 scripts/compare_signing.py Orchid-resign.ipa
python -B -X utf8 scripts/compare_signing.py Orchid-resign.ipa Signed.ipa
python -B -X utf8 scripts/compare_signing.py --from-editor Pulse-01.ipa Pulse-signed.ipa
python -B -X utf8 scripts/device_report.py Report.ips
~~~

仅需在本机比对描述文件设备列表时加 `--check-device`，从终端私密输入。不要上传私钥、完整描述文件、设备标识或证书。日志分类器只读取本地 UTF-8 文本或一份 .ips，输出固定类别、已知进程和框架名称，不输出原始行。未知结果不能排除故障。

重签对照会检查代码、资源、加载命令、平台、签名封装、证书一致性与权限。CMS 使用内容完整性校验，未做 Apple 信任链和在线撤销检查，也未验证描述文件内部 DER 授权内容。不带具体设备列表的配置仍需额外核实资格。即使所有检查通过，真实安装和启动仍是独立验收项。

## 读取自己的工程

整体复制到本机 Orchid 文稿目录，保留相对目录，刷新后从「打开」选择。工程摘要只读，修改源文件后先保存。普通 UTF-8 文本单文件最大 256 KiB，源文件清单最多 12 项、128 KiB，stdin.txt 最多 16 KiB。读取 .xcodeproj 时解析最多 1 MiB 的 project.pbxproj。仅支持一个可执行目标，显式成员或受限的同步目录和排除项。命令行目标需要一个 main.swift，原生目标限定可用的 Swift、C 和 Objective-C 子集。

工作区读取器限 UTF-8 XML、128 KiB、16 个不同的本地 .xcodeproj，清单合计最多 4 MiB。支持相对 group 和 container 引用，不跟随符号链接，不读取绝对路径或父级路径。工作区内按一个工程构建，不解析跨项目构建顺序或方案参数。

不运行任意构建脚本，不安装第三方包或编译器插件，不提供完整 UIKit SDK、SwiftUI 构建、Interface Builder、LLDB、目标模拟器或 Xcode 私有服务。Swift/WASI 的运行与 ARM64 的打包是两条独立路径。应用不会自行安装、签发或执行刚生成的原生应用。
