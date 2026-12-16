# Native compiler

The prebuilt AArch64 library is the open source XTool Mobile Compiler Engine,
revision clang-lld-swiftmodules-v6 from
https://github.com/hazerbvisor/xtool-ipadOS-port/tree/a75d464e0d5e80d47c9086bc243d527d5e0c2b9c .
The archive, extracted SHA-256, expected entry points and dependency set
are pinned in native/engine.py. The upstream source includes CompilerEngine/
and scripts/build-mobile-compiler-engine.sh. The upstream library reports
Swift 6.3.2 with Clang and Mach-O LLD. It has not been independently rebuilt
from the full LLVM and Swift source history. The binary was packaged as OrcCC
with a framework install name. Only in the separate simulator configuration,
its build platform field was changed to the iOS Simulator. Signatures are
generated for each package. No Apple SDK, Xcode executable, certificate or
private provisioning profile is included.

References for the compiler source dependencies at swift-6.3.2-RELEASE
include https://github.com/swiftlang/swift ,
https://github.com/swiftlang/llvm-project and
https://github.com/swiftlang/swift-cmark . See the corresponding license files.
