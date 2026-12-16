# Orchid for iPad

Orchid 是独立的离线源码编辑器及 AppKit 兼容实验。Mac 端使用 AppKit 编译，iPad 端保留主程序的 ARM64 代码段，转换加载命令并接入基于 UIKit 的框架。编辑、Swift/WASI 编译运行和小型原生工程打包均在本地进行，无需远程桌面。

**原版 Apple Xcode 在 iPadOS 的启动未获成功。** 本仓库不包含 Apple IDE、Apple SDK 归档、个人密钥或描述文件。模拟器已验证的操作范围与未验证的真机项目分别记录。

- [研究报告](REPORT.md) 记录原版 Xcode 安装失败、五版 Mac 对照、加载路径和符号缺口。
- [试装与使用](ORCHID.md) 说明如何重签、打开工程、运行样例以及在本机诊断。
- [构建与测试记录](EDITOR-RESULTS.md) 列出验证过的提交、Actions 作业和测试边界。
- [上游快照](reference/README.md) 来自 [macos-on-ios-public](https://github.com/zorrobyte/macos-on-ios-public/tree/c2562a333d4de4c08da4ceb4a4f1485bddb84e04)，保留 MIT 许可和原说明。上游自带脚本需要开发签名和设备。本实验自己的云端工作流无需个人证书。

## 最新完整验证的编辑器

[0.14.3，build 23](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49732446086) 使用单独从开源源码重建的原生编译器。M4 模拟器 18.5、26.2、27.2 通过，另有 [26.5 跨应用文件导入和编译](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49739161886)。详情和原始摘要见 [测量记录](EDITOR-RESULTS.md)。物理设备和 NB 重签仍待验证。

## 从源码构建

公开工作流均为手动触发，没有 push 或定时构建。请在自己的副本和空白测试环境中运行，避免连接含个人文稿的设备。使用托管 Apple Silicon macOS 的预装 Xcode。下列命令在有权限的仓库根目录执行。

~~~sh
gh workflow run build-ipa.yml --ref main
gh workflow run editor.yml --ref main
gh run list --limit 8
~~~

第一个工作流从最小 MacProbe 开始。Local editor 工作流还会准备 SwiftSyntax、Swift/WASI、SourceKit、开源 Swift 模块、原生编译器、样例工程和 XCTest，最终输出 Editor-evidence。用 `gh run view RUN_ID` 查看各作业和结果，`gh run download RUN_ID -n Editor-evidence -D evidence` 将编辑器包与日志下载到空目录。失败时查看 `gh run view RUN_ID --log-failed`，构件只保留有限时间。

| 工作流 | 可复核的范围 |
|---|---|
| build-ipa、launch、menu、cocoa | MacProbe，主类和窗口，菜单与文档，Swift AppKit |
| navigator、rich、bindings | 层级树，TextKit 和 RTF，筛选与 Cocoa 显示绑定 |
| desktop、loader、host | 预装 Xcode 的映像、已解析加载路径和桌面 IDE 交互 |
| install、extensions、grid | 新建模拟器，提交未改动的桌面包及自写扩展正反对照，比较七种包与加载命令组合并记录触控 |
| named、sheets | 用自己的程序测试桌面导入名称能否链接，以及主类、菜单和弹窗是否能交互 |
| collection、editor、replay | 多工程输入，编译编辑器，交互测试和重放已生成的模拟器程序 |
| windows | 在 Windows 交叉构建小型 Swift/C/Objective-C 应用，再用 Mac 校验与测试 |
| stock-entry、launchers、packages、order | 同一命令环境里的桌面进程、窗口、崩溃栈和包布局对照 |
| preflight、graph-preflight、own-load | 原始映像的只读预检与自写库的实际加载对照 |
| archive、files、handoff | 解析自写 NIB 菜单，系统选择器，跨应用导入、编译和交互 |
| local-check、swift-build | 小型重签诊断，单独实验开源的 Swift Build |
| compiler-source | 在 macOS 上从指定源码尝试构建 iPhoneOS 版编译器库，默认仅先构建生成器 |

在 Windows 上准备 Python 3.10+、7-Zip 和带 rust-lld 的 Rust MSVC 工具链。复现记录使用 1.100.1-x86_64-pc-windows-msvc。以下脚本只在工作目录提取按 SHA-256 固定的开源工具，首次下载较大。它负责四个小程序，完整编辑器仍用上面的 Mac 工作流。

~~~powershell
./native/windows.ps1 -Fetch
./native/windows.ps1 -Dest work/second-output
python -B -X utf8 native/windows_pair.py out/windows --original work/second-output --identical
~~~

## 依赖和边界

- [Swift/WASI 构件](https://github.com/tothambrus11/swift-toolchain-wasm) 由 editor/compiler/assets.py 固定哈希，许可及依赖锁在 editor/compiler/vendor。运行时由 WebKit 在本机处理，输入文件须可信。
- [Swift.org](https://www.swift.org/) 的开源 6.3.2 模块由 native/stdlib.py 按清单提取。标准原生构建使用 [XTool 移动端移植](https://github.com/hazerbvisor/xtool-ipadOS-port/tree/a75d464e0d5e80d47c9086bc243d527d5e0c2b9c) 的固定版本动态库，见 native/engine.py 和 native/Notices。编译器的独立源码构建走另一套输入，不能把预编译版本称为独立重建。
- [Apple 官方支持说明](https://developer.apple.com/support/xcode/)、[Xcode 与 SDK 协议](https://www.apple.com/legal/sla/docs/xcode.pdf) 和 [描述文件说明](https://developer.apple.com/documentation/technotes/tn3125-inside-code-signing-provisioning-profiles) 是理解平台、签名与分发范围的参考。Apple 软件留在主机，未移除平台保护或绕过代码签名。

## 复现源码版原生引擎

在仓库根目录运行下列 PowerShell 命令。源码版只重建原生 Swift、Clang 和 Mach-O LLD 共用的编译器库。Swift/WASI、SourceKit、标准库模块、SwiftSyntax 及构建时使用的宿主工具各有独立来源。开发编译和 UI 回归需要托管 Mac，但安装后的编辑与编译实验都在应用本地进行。

~~~powershell
gh workflow run compiler-source.yml --ref main -f stage=build
gh run list --workflow compiler-source.yml --limit 3
~~~

将本次运行编号填给 `$run`。先复核日志及解压后库的哈希，再让原生最小程序与编辑器使用同一份库。在自己仓库内重新构建会得到新的运行编号和摘要，须使用当前仓库仍然有效的构件。托管构件保留期为 7 天。

~~~powershell
$run = Read-Host '本次 compiler-source 运行编号'
gh run watch $run --exit-status
if ($LASTEXITCODE) { throw '源码构建失败' }
gh run download $run -n Source-build -D "source-$run"
$digest = ((Get-Content "source-$run/engine-sha256.txt" -First 1) -split '\s+')[0]
python -B -X utf8 native/engine_inspect.py "source-$run/source-engine.zip" --report "source-$run/inspect.json"
if ($LASTEXITCODE) { throw '平台或入口检查失败' }
$report = Get-Content "source-$run/inspect.json" -Raw | ConvertFrom-Json
if ($report.'source-engine.zip'.sha256 -ne $digest) { throw '摘要不一致' }
gh workflow run native.yml --ref main -f "engine_run=$run" -f "engine_sha256=$digest"
gh run list --workflow native.yml --limit 3
~~~

等原生作业成功。下载 Native-evidence 至空目录，再执行下列检查。

~~~powershell
$trial = Read-Host '本次 native 运行编号'
gh run watch $trial --exit-status
if ($LASTEXITCODE) { throw '最小编译器试验失败' }
gh run download $trial -n Native-evidence -D "trial-$trial"
python -B -X utf8 native/verify_rebuild.py "trial-$trial" $digest --engine "source-$run/source-engine.zip"
if ($LASTEXITCODE) { throw '原生运行记录未吻合' }
gh workflow run editor.yml --ref main -f "engine_run=$run" -f "engine_sha256=$digest"
~~~

判定标准包含五项。先故意对 iOS 对象指定 macOS，链接器须拒绝且不产生结果。随后的有效目标必须在同一进程链接成功。两个由应用生成的模拟器产品须经过系统安装与启动，分别报告 42 和 3。完整编辑器须实测文件编辑、编译错误、改正后编译、导出和二次启动。真机签名、真机内存和离线操作另行验收。
