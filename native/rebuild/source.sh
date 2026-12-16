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
    local digest
    case "$name" in
      llvm-project) digest=70e6e342b9505d5cf912f3368620fe665eb8a177a1f5b843f31a253c1827d1c0;;
      swift) digest=7b67785f8969cc765ad2300e6350cce0196bbe4f0386e24cdf8ae7524cc310b9;;
      cmark) digest=1c51659bd47c34df1c8976f893adc43ba039a98f6eac4fa95d53d1e08ba6072a;;
      *) echo "Unpinned archive"; return 2;;
    esac
    shasum -a 256 "$archive" | tee -a out/archives.txt
    echo "$digest  $archive" | shasum -a 256 -c -
    mkdir "$dst"
    local unpack=(tar -xzf "$archive" -C "$dst" --strip-components=1)
    if test "$name" = llvm-project; then
       unpack+=(--exclude='*/llvm/test/*' --exclude='*/clang/test/*' --exclude='*/lld/test/*' --exclude='*/lldb/test/*' --exclude='*/clang-tools-extra/test/*')
    fi
    "${unpack[@]}"
    test -f "$dst/CMakeLists.txt" || test -f "$dst/llvm/CMakeLists.txt"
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
