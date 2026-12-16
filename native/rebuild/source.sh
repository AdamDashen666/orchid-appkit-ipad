#!/bin/bash
# Source versions resolved from swift-6.3.2-RELEASE. Never acquire a third-party copy of the Apple SDK.
set -euo pipefail
export base="$PWD/work/rebuild"
export src="$base/src"
export gen="$base/host-tools"
export build="$base/build-ios"
export llvmPin=4e6cdf5caf79efbe1fab78387437ad6372c4b8df
export swiftPin=cd8d8ad0019e4e291906b311e0d25d7039cddc9c
export cmarkPin=924936d0427cb25a61169739a7660230bffa6ea6
export enginePin=a75d464e0d5e80d47c9086bc243d527d5e0c2b9c
export IOS_SDK="$(xcrun --sdk iphoneos --show-sdk-path)"
export SWIFTC="$(xcrun --find swiftc)"
export RUNTIME="$(dirname "$(dirname "$SWIFTC")")/lib/swift"
mkdir -p "$src" out
function sourceAt() {
    local project=$1 rev=$2 name=$3 dst
    dst="$src/$name"
    if test -f "$dst/.orchid-rev"; then test "$(cat "$dst/.orchid-rev")" = "$rev"; return; fi
    test ! -e "$dst"
    echo "Acquiring $project at $rev"
    local archive=$base/$name.tgz
    curl -fsSL --proto '=https' --proto-redir '=https' --retry 4 --retry-all-errors --connect-timeout 30 --max-time 900 "https://codeload.github.com/$project/tar.gz/$rev" -o "$archive"
    shasum -a 256 "$archive" | tee -a out/archives.txt
    mkdir "$dst"
    local unpack=(tar -xzf "$archive" -C "$dst" --strip-components=1)
    if test "$name" = llvm-project; then
       unpack+=(--exclude='*/llvm/test/*' --exclude='*/clang/test/*' --exclude='*/lld/test/*' --exclude='*/lldb/test/*' --exclude='*/clang-tools-extra/test/*')
    fi
    if test "$name" = xtool; then
       unpack+=("--include=xtool-ipadOS-port-$rev/CompilerEngine/*" "--include=xtool-ipadOS-port-$rev/scripts/*.sh" "--include=xtool-ipadOS-port-$rev/LICENSE.md")
    fi
    "${unpack[@]}"
    test -f "$dst/CMakeLists.txt" || test -f "$dst/llvm/CMakeLists.txt" || test -f "$dst/CompilerEngine/CMakeLists.txt"
    echo "$rev" > "$dst/.orchid-rev"
    du -sh "$dst"
}
function prepareMac() {
    test "$(uname -m)" = arm64
    (uname -m; sw_vers; sysctl hw.ncpu hw.memsize; df -h .; xcodebuild -version; "$SWIFTC" --version; cmake --version; ninja --version; echo "$IOS_SDK"; echo "$RUNTIME") | tee out/rebuild-system.log
    test -d "$IOS_SDK" && test -d "$RUNTIME/iphoneos"
    sourceAt swiftlang/llvm-project "$llvmPin" llvm-project
}
function checkGen() {
    for tool in llvm-tblgen clang-tblgen; do
        file "$gen/bin/$tool"
        "$gen/bin/$tool" --version
    done
    "$gen/bin/clang-tblgen" -gen-clang-attr-classes -I"$src/llvm-project/clang/include" \
        -I"$src/llvm-project/llvm/include" "$src/llvm-project/clang/include/clang/Basic/Attr.td" -o "$base/Attributes.inc"
    test -s "$base/Attributes.inc"
    shasum -a 256 "$gen/bin/"*-tblgen "$base/Attributes.inc" | tee out/tablegen-hashes.log
}
