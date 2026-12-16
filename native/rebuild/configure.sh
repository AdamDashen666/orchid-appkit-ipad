#!/bin/bash
# The CMake switches follow the MIT-licensed XTool mobile library build.
# Use Xcode's installed SDK and toolchain directly on a disposable Apple Silicon host.
set -eo pipefail
source native/rebuild/source.sh
set +u  # Apple Bash 3.2 treats empty optional argument arrays as unset.
test "$(uname -m)" = arm64
test -f "$gen/bin/clang-tblgen"
export XTOOL_COMPILER_WORK="$base"
sourceAt swiftlang/swift "$swiftPin" swift
sourceAt swiftlang/swift-cmark "$cmarkPin" cmark
python3 - "$src" <<'PY'
import json,sys,hashlib
from pathlib import Path
source=Path(sys.argv[1])
repo=Path('native/rebuild')
meta=json.loads((repo/'xtool-source.json').read_bytes())
for n,h in meta['sha256'].items():
    assert hashlib.sha256((repo/'xtool'/n).read_bytes()).hexdigest()==h,n
path=source/'swift/CMakeLists.txt'
text=path.read_text()
old='elseif(SWIFT_INCLUDE_TOOLS)\n  find_package(cmark-gfm CONFIG REQUIRED)'
new='elseif(SWIFT_INCLUDE_TOOLS AND NOT "cmark" IN_LIST LLVM_EXTERNAL_PROJECTS)\n  find_package(cmark-gfm CONFIG REQUIRED)'
assert old in text or new in text
if old in text:path.write_text(text.replace(old,new,1))
PY
bash native/rebuild/xtool/scripts/patch-mobile-compiler-ios-sources.sh
python3 native/rebuild/macho_target.py "$src/llvm-project"
python3 native/rebuild/darwin_link.py copy "$base"
mkdir -p "$base/empty-string-processing" "$base/empty-swift-syntax" "$base/package"
target=arm64-apple-ios16.0
cc=()
if command -v ccache >/dev/null; then
    cc=(-DCMAKE_C_COMPILER_LAUNCHER=ccache -DCMAKE_CXX_COMPILER_LAUNCHER=ccache)
fi
cmake -S "$src/llvm-project/llvm" -B "$build" -G Ninja \
    -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_SYSTEM_NAME=iOS -DCMAKE_SYSTEM_PROCESSOR=arm64 \
    -DCMAKE_OSX_SYSROOT="$IOS_SDK" -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_OSX_DEPLOYMENT_TARGET=16.0 \
    -DCMAKE_TRY_COMPILE_TARGET_TYPE=STATIC_LIBRARY -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
    -DCMAKE_C_COMPILER="$(xcrun --find clang)" -DCMAKE_CXX_COMPILER="$(xcrun --find clang++)" \
    -DCMAKE_C_COMPILER_TARGET="$target" -DCMAKE_CXX_COMPILER_TARGET="$target" \
    -DCMAKE_Swift_COMPILER="$SWIFTC" -DCMAKE_Swift_COMPILER_TARGET="$target" -DCMAKE_Swift_COMPILER_FORCED=ON \
    -DCMAKE_Swift_FLAGS="-sdk $IOS_SDK -resource-dir $RUNTIME" \
    -DCMAKE_C_FLAGS_RELEASE="-Os -DNDEBUG" -DCMAKE_CXX_FLAGS_RELEASE="-Os -DNDEBUG" \
    -DCMAKE_INSTALL_NAME_TOOL="$(xcrun --find install_name_tool)" \
    -DBUILD_SHARED_LIBS=OFF -DBUILD_TESTING=OFF -DLLD_BUILD_TOOLS=OFF -DCMAKE_MACOSX_BUNDLE=OFF \
    -DLLVM_ENABLE_PROJECTS="clang;lld" -DLLVM_EXTERNAL_PROJECTS="cmark;swift;xtoolcompiler" \
    -DLLVM_EXTERNAL_CMARK_SOURCE_DIR="$src/cmark" -DLLVM_EXTERNAL_SWIFT_SOURCE_DIR="$src/swift" \
    -DLLVM_EXTERNAL_XTOOLCOMPILER_SOURCE_DIR="$base/apple-engine" \
    -DLLVM_TARGETS_TO_BUILD=AArch64 -DLLVM_HOST_TRIPLE="$target" -DLLVM_DEFAULT_TARGET_TRIPLE="$target" \
    -DLLVM_TABLEGEN="$gen/bin/llvm-tblgen" -DCLANG_TABLEGEN="$gen/bin/clang-tblgen" \
    -DLLVM_BUILD_TOOLS=OFF -DLLVM_BUILD_UTILS=OFF -DLLVM_INCLUDE_TOOLS=ON -DLLVM_INSTALL_TOOLCHAIN_ONLY=ON \
    -DLLVM_BUILD_LLVM_DYLIB=OFF -DLLVM_LINK_LLVM_DYLIB=OFF -DLLVM_ENABLE_ASSERTIONS=OFF \
    -DLLVM_INCLUDE_TESTS=OFF -DCLANG_INCLUDE_TESTS=OFF -DLLVM_INCLUDE_BENCHMARKS=OFF \
    -DLLVM_INCLUDE_EXAMPLES=OFF -DLLVM_INCLUDE_DOCS=OFF -DLLVM_ENABLE_LIBXML2=OFF \
    -DLLVM_ENABLE_LIBEDIT=OFF -DLLVM_ENABLE_ZLIB=OFF -DLLVM_ENABLE_ZSTD=OFF \
    -DCLANG_BUILD_TOOLS=OFF -DCLANG_TOOL_LIBCLANG_BUILD=OFF -DCLANG_TOOL_INDEXSTORE_BUILD=OFF \
    -DCLANG_TOOL_CLANG_SHLIB_BUILD=OFF -DCLANG_ENABLE_ARCMT=OFF -DCLANG_ENABLE_STATIC_ANALYZER=OFF \
    -DSWIFT_HOST_VARIANT=iphoneos -DSWIFT_HOST_VARIANT_SDK=IOS -DSWIFT_HOST_VARIANT_ARCH=arm64 \
    -DSWIFT_PRIMARY_VARIANT_SDK=IOS -DSWIFT_PRIMARY_VARIANT_ARCH=arm64 \
    -DSWIFT_SDK_IOS_PATH="$IOS_SDK" -DSWIFT_SDK_IOS_ARCHITECTURES=arm64 \
    -DSWIFT_SDK_IOS_DEPLOYMENT_VERSION=16.0 -DSWIFT_DARWIN_DEPLOYMENT_VERSION_IOS=16.0 \
    -DSWIFT_NATIVE_LLVM_TOOLS_PATH="$gen/bin" -DSWIFT_NATIVE_CLANG_TOOLS_PATH="$gen/bin" \
    -DSWIFT_NATIVE_SWIFT_TOOLS_PATH="$(dirname "$SWIFTC")" -DBOOTSTRAPPING_MODE=HOSTTOOLS \
    -DSWIFT_BUILD_IMMEDIATE_MODE=OFF -DSWIFT_BUILD_SWIFT_SYNTAX=OFF \
    -DSWIFT_ENABLE_EXPERIMENTAL_STRING_PROCESSING=OFF -DSWIFT_ENABLE_DISPATCH=OFF \
    -DSWIFT_BUILD_SOURCEKIT=OFF -DSWIFT_INCLUDE_TESTS=OFF -DSWIFT_INCLUDE_DOCS=OFF \
    -DSWIFT_BUILD_REMOTE_MIRROR=OFF -DSWIFT_BUILD_DYNAMIC_STDLIB=OFF -DSWIFT_BUILD_STATIC_STDLIB=OFF \
    -DSWIFT_BUILD_DYNAMIC_SDK_OVERLAY=OFF -DSWIFT_BUILD_STATIC_SDK_OVERLAY=OFF \
    -DSWIFT_BUILD_STDLIB_EXTRA_TOOLCHAIN_CONTENT=OFF -DSWIFT_BUILD_PERF_TESTSUITE=OFF \
    -DSWIFT_PATH_TO_STRING_PROCESSING_SOURCE="$base/empty-string-processing" \
    -DSWIFT_PATH_TO_SWIFT_SYNTAX_SOURCE="$base/empty-swift-syntax" \
    -DLLVM_PARALLEL_LINK_JOBS=1 "${cc[@]}"
ninja -C "$build" -n XToolCompilerEngine > "$base/plan.txt"
python3 native/rebuild/darwin_link.py check "$base"
tail -8 "$base/plan.txt"
wc -l "$base/plan.txt"
df -h .
echo ORCHID_ENGINE_CONFIGURED
