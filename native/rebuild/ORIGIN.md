# Native compiler built from source

This source build uses the XTool Mobile Compiler Engine C interface from
[xtool-ipadOS-port](https://github.com/hazerbvisor/xtool-ipadOS-port/tree/a75d464e0d5e80d47c9086bc243d527d5e0c2b9c).
The build scripts use the Swift 6.3.2 release and the following revisions.

- [Swift](https://github.com/swiftlang/swift/tree/cd8d8ad0019e4e291906b311e0d25d7039cddc9c)
- [LLVM, Clang and LLD](https://github.com/swiftlang/llvm-project/tree/4e6cdf5caf79efbe1fab78387437ad6372c4b8df)
- [swift-cmark](https://github.com/swiftlang/swift-cmark/tree/924936d0427cb25a61169739a7660230bffa6ea6)

The native/rebuild scripts document the iPhoneOS build adjustments, including
Mach-O target checking and the four exported C functions. The compiler is
linked with the open source components' own licenses. The included license
files and native/rebuild/xtool-source.json record their provenance.

Only the simulator copy changes the library's build platform marker to
iOS Simulator. The app packages the framework with its own install name
and signs it as a nested component. The language modules and the separate
Swift/WASI and SourceKit tools use other pinned upstream artifacts.
The package does not contain Apple's Xcode or Apple platform SDK archives.
