# Orchid for iPad · AppKit portability lab

Orchid is a small, independent source editor. The macOS executable is built against AppKit. The iPad package keeps the same ARM64 instructions and links to a UIKit-backed compatibility framework. No remote desktop is involved.

The lab does **not** provide Xcode for iPad. Stock Xcode is used on Apple Silicon Macs as a host compiler and as a comparison target. There is no Apple IDE binary, SDK archive, personal key or provisioning profile in this repository.

## Experiments

- `editor` contains the Mac client, compatibility layer, project reader, local Swift/WASI compiler, language service integration and UI tests.
- `native` contains the in-process ARM64 compiler adapter, a limited linker interface and small UIKit applications. Exported iPhoneOS apps require separate development signing. Simulator tests install a separate build through the host system.
- `launch`, `nib` and `cocoa` exercise an original Mac application, document and menu handling, platform-specific Metal shaders and a Swift AppKit client.
- `scripts` contains package integrity checks, Windows replay tools, and read-only Xcode dependency reports. `host` observes the desktop IDE on disposable runners.
- `reference` is the upstream [macos-on-ios-public snapshot](https://github.com/zorrobyte/macos-on-ios-public/tree/c2562a333d4de4c08da4ceb4a4f1485bddb84e04). Its MIT license and upstream documentation are included.

## Reproduce

Choose the **Local editor** workflow on the Actions page and run it manually. The job requires an Apple Silicon macOS runner, Xcode, Metal tools, Ruby xcodeproj, Node and a compatible iPad simulator runtime. It uses fresh test containers. Do not point the test scripts at a device containing personal data. Use **iPad MacProbe** first to test a minimal app. Successful compilation and a simulator run do not establish physical iPad compatibility.

The editor embeds pinned open-source WASI components and a separately built mobile compiler engine. The original sources and notices are identified in `editor/compiler/vendor`, `native/Notices`, `native/stdlib-lock.json`, and `native/engine.py`. Engine binaries are downloaded and verified at build time. The mobile compiler has not been rebuilt independently from LLVM and Swift source. Use trusted source files only. The app does not request private entitlements or execute newly generated native code.

All workflows in this source distribution are manual. No credentials or signing secrets are required.
