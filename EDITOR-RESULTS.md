# 可复核的测试记录

以下运行编号均来自 [公开的 GitHub Actions](https://github.com/AdamDashen666/orchid-appkit-ipad/actions)。构件会过期，实验用的日志、截图和离线检查工具随本机交付目录保留。每轮作业需按平台单看结果，不能只根据作业总状态下结论。

## Orchid 0.15.3，build 27

- [构建和两组补充测试](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/50134628712) 的源码为 `4cca26b26a85f9e113169f72bd30f898eb77da48`。在 `Editor-evidence` 构件 17157144214 中，设备原件 `Orchid-resign.ipa` 的 SHA-256 为 `9de79af837cc8043448d4bd2a3c15b474b310c25ab17effef5ef33b685f70592`。此值是文件摘要，GitHub 外层 ZIP 摘要不同。使用个人证书重签后不应再比较文件整体摘要。
- `simulator-only` 构件 17155897163 内的 `simulator-only.tar` 为 `8f9b91888173b336dd456449bfb7b901086fa8dea90479a974aa7f2528ed7ed1`。这是不同的平台目标，不能用作设备安装包。
- 首版[候选构建](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/50127148935)在 Pulse 导出后因 CoreText 截断提示混入控制台而失败。确认两组环境原始报错，增加到 30 项诊断样例，再复核修复后的完整交互流程。
- [方法类型复核](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/50138408493)在 27.2 确认 304 项中匹配从 173 增至 174。直接解析两版的设备和模拟器适配层后，498 个实现中仅发现 NSAlert 的样式读写类型从有符号改为无符号。本次没有解决缺失的 107 个方法和 23 个类缺失项。
- [文稿导入](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/50138396345)重新核验外部原件、独立副本、编译及子应用点击。 [存档单独启动](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/50143973827)在新的 11 英寸 M4、系统 27.2 模拟器分别安装并启动编辑器、Orchard 和 Pulse。

### 新版五组复核

| M4 模拟器 | 系统 | 实际测试记录 | 11 份原始导出与构建 26 首组的比较 |
| --- | --- | --- | ---: |
| 11 英寸 | 26.2 | [新版主作业](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/50134628712) | 11 / 11 |
| 13 英寸 | 18.5 | 同次运行中的 18.5 复测 | 11 / 11 |
| 13 英寸 | 26.2 | [独立复测](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/50138371454) | 11 / 11 |
| 13 英寸 | 26.5 | [独立复测](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/50138384693) | 11 / 11 |
| 13 英寸 | 27.2 | 同次运行中的 27.2 复测 | 11 / 11 |

各次用同一份构建 27 模拟器输入，六个映像摘要一致。每组都包含一次预期类型错误和修复，最终得到五个设备包、五个模拟器 ZIP 和一个 WASM。新版的 55 个文件与基准 26 首组按各自文件名逐一比较，全部相同。新版四次复测相对新版首组仍有每组十个 Swift 目标文件摘要变化，十二个 Clang 目标一致。参见 `Evidence/Update/exports.csv`。该结论限于自带的少量示例。

[新版独立启动记录](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/50143973827) 另在 11 英寸、27.2 的 M4 模拟器上从原始 TAR 校验并分别安装、启动三个应用。归档的 SHA-256 为 `8f9b91888173b336dd456449bfb7b901086fa8dea90479a974aa7f2528ed7ed1`，与构建 26 字节数相同，内容不同。两版在测试中交换输入和启动记录会被拒绝。

### 新版的源码重建

[0.15.3 独立重建](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/50148818550)在新的 macOS 作业里按锁定的输入从空目录重建。与交付的构建 27 比较，四个映像的指令段和所查加载信息一致，132 份规则摘要一致。三个内嵌框架可执行文件逐字节相同，主程序整文件和整个 IPA 不同。重建 IPA 的 SHA-256 为 `2e0df0f28230697755dd94533c7669931b96b4acc0b63ff92420a11cc10c3719`。保留主构建原件供试装。复核数据见 `Evidence/Update/Rebuild`。

这轮也观察到相同的路径影响。主程序在规范路径、嵌套路径、映射回规范路径下的指令段大小分别是 9,797,252、9,797,248 和 9,797,252 字节。映射恢复了指令段的一致性，无法据此判断整个签名文件的所有差异都由路径造成。

### 指令段相同后又检查了哪些内容

对自写的 Orchid 主程序进一步核对。构建 26 与 27 的 `__text` 相同，但在实际调用时还会经过链接器生成的跳转代码。两版的 Mac 程序及设备程序各自比较，发现除了 UUID 与签名区域之外，还有 462 条 ARM64 加载指令存在差异。

| 区域 | 变化的指令条数 | 构建 26 使用的指针槽 | 构建 27 使用的指针槽 |
| --- | ---: | ---: | ---: |
| `__stubs` | 1 | 469 | 470 |
| `__objc_stubs` | 461 | 470 | 469 |

`Source/scripts/compare_entries.py` 对每处实际解码页地址、加载偏移及跳转寄存器，沿指针所在的动态链接修正链和间接符号表分别核对。以 0 开始计数，两个槽都对应导入项 58、符号索引 94718，指向 `/usr/lib/libobjc.A.dylib` 的 `_objc_msgSend`。这项比较验证了链接目标，并未验证每次发送消息时的接收者和返回值。

对同一构建的 Mac 和设备程序，在首个 16 KiB 之后直到签名区之前的 20,907,440 字节完全一致，两版均如此。构建 27 的 Mac 包内主程序与独立构建的 Mac 样本在签名数据之前仅有 `__LINKEDIT` 大小和签名长度字段的差异。两次独立构建使用规范路径和虚拟映射路径所得的自写 Mac 程序，四份文件内容全部相同。上述最后两项检查针对 Mac 样本，没有保留独立重建的第二份设备 IPA 用于逐字节定位差异。

## Orchid 0.15.2，build 26

- [基准构建与 18.5、27.2 复测](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/50097697203) 对应 `9c50eb7f75eaaf445e65d697b344d0fafda06978`。主编辑器为设备版 iPadOS 18 及以上，构件 `Editor-evidence` 17141436450 中原包的 SHA-256 为 `aec9f5e54a0cf7ab93b9ea344464a6601ffdeec5a09c8aff17ef669f0218fa59`。
- [13 英寸 26.2](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/50112558015) 和 [13 英寸 26.5](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/50114668275) 复用了首组 11 英寸 26.2 的六个程序映像。五组各得到同样的五个设备 IPA、五个模拟器包与一份 WASM。每组 6 次原生构建包括一次预期的类型错误和修复。
- 系统选择器的导入实测覆盖 [26.2](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/50109190384)、[26.5](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/50102917447) 和 [27.2](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/50102928647)。应用编辑的是副本。命令行示例从 42 改成 56，Field Notes 另行安装后从 45 调到 52，再复位为 45。
- [独立重建](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/50115454850) 确认 SwiftSyntax 的编译路径影响主程序的指令段。核准路径映射后，4 个指令段与加载命令均可重现，完整 IPA 仍存在签名与资源差异。
- [中间文件实测](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/50131838994) 在用同一编辑器重编的 Swift 目标文件中观察到模块哈希差异。[独立启动](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/50122904414) 只测试三个模拟器应用的存档、签名和启动。
- [Windows 与 Mac 的交叉复核](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/50138522309) 从源码重编。固定 Clang 前端、LLD 21.1.6 和打包规则后，三份 Swift 案例的六个原始导出件与编辑器的整个文件逐字节相同。额外的纯 C 案例也通过界面检查。只执行受支持的项目和编译选项。

## 独立构建工具

- [OrchidForge](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/50084962123) 支持单个可编辑 Swift 源文件的成功构建、故意错误和恢复，应用名称和摘要与编辑器的包分开核对。
- [OrchidBuild](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49740690621) 单独观察进程内的 Swift Build 服务，对照公开源码和 132 份规则。
- [Orchid Check](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49728261056) 用两个自写框架和独立触摸计数检查小包是否正确重签。这三个应用均未完成 NB 助手和用户物理设备验收。


## Orchid 0.14.3，build 23

[49732446086](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49732446086) 的三个作业均成功。设备包对应提交 `e9471ff1b3d1a05f276b59fe5edf3f78a03d5682`，共 163,625,269 字节，重签前 SHA-256 为 `02e728607f5511a02144a32cc04d37fefb573580564a8cbde797731c9260e391`。Mac 与设备主程序的代码段相同，9,792,392 字节，摘要为 `040839147184567e83eaec68d3793ab9ca90ccbf571ec068aef02e48f24fd936`。

| 本轮环境 | 实际通过的项目 |
|---|---|
| 托管 Apple Silicon Mac | 从同一 AppKit 客户端生成 Mac、iPhoneOS、iOS Simulator 产品，启动 Mac 版本，与桌面 Xcode 构建样例对照 |
| M4 11 英寸模拟器 26.2 | 编辑、源码错误和恢复、补全与跳转、Swift Testing、文件树、工作区、系统面板取消、离线工具链、原生打包与独立应用交互 |
| M4 13 英寸模拟器 18.5、27.2 | 重放同一归档，核对 5 个二进制文件哈希，复测交互。WASM 文件一致，4 个导出设备程序的代码段与 26.2 一致 |
| Windows | 重放平台、库路径与 LC_RPATH 变换，复核 177 个 IPA 成员、90 个 ARM64 纯算术用例、4 个编译器入口和 7 次合成重签 |
| NB 助手及物理 M4 | 未取得重签输出，未验证安装、启动、内存、导出、离线运行或子应用 |

### 从另一应用导入并运行

[49739161886](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49739161886) 复用 build 23 的同一模拟器程序，在 M4 11 英寸 26.5 中从另一个应用选择 DailyMeasure.swift，首次运行输出 42。把副本改成 `print(7 * 8)`，保存运行输出 56。再次通过系统面板导入 Field Notes 文件夹中的 Orchard.xcodeproj，识别 Score.swift 和 Window.m，排除 Excluded.swift。导出的模拟器程序由托管机经系统安装，启动和两次点击得到 45 → 52 → 45。原目录六个文件哈希全部保持不变，本地副本保留五个，未复制共享方案。重开单文件仍是修改后的内容。

Windows 比对首次导出、源工程变化后的导出和跨应用导出的代码段。后两者相同，均不同于原始版本。额外运行三个产品共 27 个 ARM64 纯函数用例。Windows 没有执行 UIKit。在 27.2 的独立选择器试验中，能够取消，进入另一应用的目录曾失败。不能从取消测试推断该系统完整导入成功。

## 源码重建后的原生引擎

[49720148581](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49720148581) 重新编译了开源 Swift、Clang 和 LLD 共用的动态库，解压后 SHA-256 为 `6deaefc900086c17b16f359518ca579a9a19f6a02a9516b863606e5e01c9ef39`。代码段 64,519,656 字节，SHA-256 为 `dcb19d33b64a6b0cb0fedf130a47e2a44b554923b2317bd0001d6864b28cefdd`。Windows 和托管 Mac 分别检查过四个引擎入口。引擎涉及的其他依赖仍以源码目录中的锁文件和许可说明为准。

[49724510787](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49724510787) 首先向同一个进程内的 LLD 提交不匹配的目标平台，观察到返回 1 且没有生成目标。随后正确的设备和模拟器目标都返回 0。由模拟器上的 Orchid Native 生成 Orchard 和 Pulse。托管机使用系统工具安装并实际启动导出的模拟器版本，各自显示 42 公里、3 杯，另用原版 Xcode 构建同源程序对照。Windows 再核对 36 个 ARM64 纯算术用例及四次临时测试签名。以上未在 iPad 上直接启动未签名的输出。

## 选择器和重签诊断

- 跨应用导入独立测试在 [26.2](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49734074257) 和 [26.5](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49730373138) 通过。测试源由另一个应用自行创建，受测应用经系统面板和文件协调器分别导入单文件与文件夹。验证两次复制的哈希和三次取消，确认取消不改变已选内容。三个平台的主程序代码段分别与各自的原桌面程序对照。单文件走系统复制，文件夹在安全作用域内协调读取。
- [26.2](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49730886225)、[26.5](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49728261056)、[27.2](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49734517398) 各自构建了独立 Orchid Check。每套均在一对可独立安装的模拟器应用上测试三次点击。正例实际加载并调用两个框架，负例明确诊断缺失第二个文件。首轮 JSON 里布尔值被写成整数，已改用 BOOL。27.2 的一次安装命令超时，改用容器和安装后内容摘要复核。没有把中断的作业当成成功记录。
- [49723109315](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49723109315) 的 build 20 只有第一个作业通过。18.5 模拟器在 WebKit 回收后，新页面准备和编译超过 UI 等待时间。27.2 首次系统文件面板打开缓慢，没找到取消按钮。源码引擎试验 [49724518651](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49724518651) 的文件树交互未改变展开状态，[49728026209](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49728026209) 的测试在第 90 秒结束，应用稍后实际输出成功。后续检测文件夹当前值、区分编译与普通点击的等待时间，并保留相同的输出校验。

## Orchid 0.13.0，build 18

[49713627116](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49713627116) 的三个作业全部通过。构建使用提交 0702df2cf3f27811d09dcdd0683929de5f8f64ce，采用第三方固定版本 XTool 引擎。设备 IPA 为 179,281,880 字节，SHA-256 为 9062a425ce15ce6f94051457f466d298f9031ae1b99bd55470c61a2f098e4cca。Mac 与设备程序的 __text 均为 9,771,732 字节，SHA-256 为 281399d185652bad2ef740b53bfcd38959a6e650d64cabc9b382145c91ee9c3b。Windows 独立重复平台与加载命令转换，复核 177 个打包成员、90 个纯算术用例和 7 次合成重签。

- AppKit 工程树增加了折叠、展开、按名称和路径搜索、无结果恢复，以及未保存时阻止切换文件。目录用于浏览，工程中的编译成员另行判断。
- 26.2 的 11 英寸、18.5 和 27.2 的 13 英寸 M4 模拟器均通过。独立复核了相同模拟器程序、WASI 输出和五份导出结果。尚无物理 iPad 或 NB 助手的签名及启动结果。
- 此版仍使用「文件」的本机文稿目录。后续导入功能的 [49717938937](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49717938937) 在三个托管 Mac 上通过工程目录、中文文件名、单文件、大小、无效文本与链接负例，两个 scheme 均能由原版 Xcode 构建。复测前的第一次尝试在工具路径比较阶段失败。这个独立测试不代表 build 18 有系统选择器。

## Orchid 0.12.0，build 16

[运行 49707374498](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49707374498) 使用源码 0eeed8dce3fe2e7484429596ddc35b804b85f140，使用第三方固定版本的 XTool 原生编译器。桌面主程序和转换产物的 __text 均为 9,752,112 字节，SHA-256 为 29940c97a9b3f415e42ff21df4b67ab29995e63ed80e19812da63b71ba258a44。设备版 IPA 为 179,250,074 字节，SHA-256 为 78c03fd6eee9d92b0598007925fdd0b6c5849feaf03f3fc1fd60ffddc11416ad。

- 全部三个作业通过。M4 11 英寸 26.2、13 英寸 18.5、13 英寸 27.2 复用了同一个模拟器归档。5 个二进制哈希、WASM 及五次导出中对应的主程序代码段分别一致。
- 在本机文稿目录内打开 Expedition.xcworkspace，选择 TrailStats 工程后运行得到 Total: 42 km。返回工作区再选择 Orchard，生成 Orchard-04.ipa。它与不经工作区选择生成的 Orchard-01.ipa 主程序代码段完全相同。三个系统上的 WASM SHA-256 均为 4016509c6776ad883abd9c31160cbca6bdccb8b0c807b61e78f21a1be95b6114。
- Windows 独立重做 Mach-O 平台及加载命令转换并对照，重新打包后 177 个归档成员内容均未改变。90 个叶子函数算例、7 次合成签名测试、设备权限结构和损坏负例均已复核。实机和 NB 助手仍待测试。

## 源码引擎实验

[49698359740](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49698359740) 的第 3,706 步链接因 ELF 的 -z 参数失败，链接命令还包含 -lrt。修正仅作用于开源引擎构建副本，保留未定义符号报错，限制导出为 4 个入口。[49714659975](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49714659975) 用预装 Xcode 26.6 和缓存的前一轮对象完成 iPhoneOS 版动态库。经主机和 Windows 独立检查，解压后库的 SHA-256 为 a58a58621cb7d4490f8cc2f1ee5f50abc5956d28226fad6ebd86a7f990288ffb。__text 为 64,518,732 字节，平台编号 2，最低目标 iOS 16，使用 iPhoneOS 26.5 SDK。导出树和符号表的 Swift frontend、Clang frontend、LLD Mach-O 与版本入口地址一致。这个实验仅重建原生引擎，Swift/WASI 及其他预编译工具仍使用独立来源。当前版本是否嵌入重建库，请看各版本的记录。

### build 19 的真实链接失败

[49717372078](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49717372078) 在 26.2 的 M4 模拟器中实际运行了 0.13.1。Swift/WASI、SourceKit、Foundation 和 Swift Testing 测试通过。进入原生打包时，Swift 编译 784 ms、Clang 编译 60 ms，两者退出 0。LLD 在 29 ms 后报不支持 iOS 平台并返回 1。没有产出成功的设备程序。此版本不作为试装推荐。

Windows 确认嵌入的编译器代码段与 49714659975 的结果一致。固定的 Swift LLVM 分支在 lld/MachO/InputFiles.cpp 中于平台匹配前直接报错。新脚本 native/rebuild/macho_target.py 对固定源码树使用 XTool 上游的构建调整，恢复 LLVM 的目标平台检查。它分别校验修改前后的完整文件哈希与差异块，其他输入会被拒绝。没有改 Apple 链接器、SDK 或系统。新的 native.yml 用错误目标和连续两次正确链接检查可重复调用性，证据需以运行记录为准。

## Orchid 0.11.2，build 14

- 源码提交 7a25643b41cb3adc974f66c6f1264380c027ab77，对应 [运行 49691932109](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49691932109)。Mac AppKit 窗口实际出现，两文件 Swift 编译、链接和 WASI 运行获得 Total: 42 km。
- ARM64 设备版 IPA 共 179,226,845 字节。SHA-256 为 `fb9b03b1da019885b9ecaea1368b2f5cd0c61a63dc470ed6ce612b0b53468013`。macOS 与 iPhoneOS 主程序的 __text 均为 9,737,464 字节，13 条直接加载命令按预期改写。没有使用个人证书。
- M4 11 英寸模拟器 26.2 和 13 英寸 18.5 通过编辑、运行和子应用测试。第一次 13 英寸 27.2 测试因键盘遮挡 Score.swift 菜单项而失败。调整 XCTest 的菜单滚动后，[复跑 49700386742](https://github.com/AdamDashen666/orchid-appkit-ipad/actions/runs/49700386742) 使用相同模拟器归档通过。三套测试的 5 个二进制哈希、WASM 和 4 个设备程序的代码段分别一致。
- Swift 测试覆盖类型错误定位、保存后重开、多文件与输入、停止和恢复、Foundation 子集、测试、定义与引用、双栏冲突保护。Orchard 先输出 42，产生故意的错误，再修正并重编译获得 45。Pulse 初值 750 mL，经点击依次显示 1000、0、0、250。独立 App 用相应的模拟器包经宿主安装，在 XCTest 中真正交互。设备版没有在模拟器中冒充物理运行。
- build 14 的原生引擎来自固定哈希的开源 XTool 项目预编译产物。独立核对了 nlist、dyld 导出树、4 个入口落在可执行代码段、依赖列表和打包前后代码段。代码段 100,493,292 字节。此项不证明从源码独立重建了该引擎。

## 分阶段证据

| 运行编号 | 测试及结果 |
|---|---|
| 49696363490 | Windows 交叉构建四个小程序。每个含 LLD 设备包、临时重签包与模拟器包。两台 Windows 上重复构建，12 份结果逐字节一致。Apple codesign 复核临时签名结构，四个对应的模拟器程序均交互通过。108 个 ARM64 算术测试只覆盖纯函数。 |
| 49693156289、49702418316 | 文件树及富文本对照。缺失符号的反例与可操作界面并存。26.2 和 27.2 通过切换文件、旋转屏幕及编辑历史测试。 |
| 49700804485、49704747499、49707115833 | 五版原版 Xcode 在 Mac 桌面完成文件和光标确认、GUI 构建及独立命令行构建。26.3 的初次采样不完整，随后重测通过。 |
| 49703401005 | 五版实际路径图与名称链接对照，包含 arm64e 依赖。首次部分作业因托管容量不足重跑。 |
| 49706880388 | 三套预装的 Xcode 16.4、26.6、27.1 均识别工作区的两份方案并构建，命令行产物输出 Total: 42 km。独立读入器测试覆盖 Unicode、工程成员、过期清单、重复项、符号链接和数量限制。 |
| 49708831029 | 26.2、27.2 的 Inspector 完成过滤、选取、绑定、富文本历史和旋转测试。 |
| 49709293969、49711557322、49711564832 | 五版原版 Xcode 的安装与启动全部被拒，五次转换后的 MacProbe 均有成功的窗口和持续运行记录。 |
| 49709301363 | 三组自写扩展对照。仅改变扩展标识符并重签，确认之前缀影响安装、进程与窗口。 |
| 49713942560 | 26.5 七组条件比较。完整转换后界面及应用内标记均记录三次点击。 |
| 49705696962 | 原版 Xcode 16.4 和 27.1 的模拟器安装均被内置扩展标识符检查拒绝。详细边界见研究报告。 |

## 仍需在物理设备上确认

NB 助手能否保留框架、资源、必要权限及描述文件，系统能否安装并持续运行，WebKit 的可用内存，设备 GPU 与独立子应用的运行都未实测。Apple 原版 Xcode 没有在 iPadOS 打开过工程。
