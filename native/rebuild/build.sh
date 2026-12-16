#!/bin/bash
set -euo pipefail
source native/rebuild/source.sh
test -f "$build/build.ninja"
export NINJA_STATUS="[%f/%t %p elapsed %es] "
# Serial link with modest compile parallelism for hosted ARM64 Mac memory limits.
ninja -C "$build" -j 3 -k 3 XToolCompilerEngine
lib="$base/package/libXToolCompilerEngine.dylib"
test -s "$lib"
file "$lib"
xcrun vtool -show-build "$lib"
otool -L "$lib" | tee out/engine-libraries.txt
nm -gUj "$lib" | grep '^_xtool_' | tee out/engine-exports.txt
for entry in swift_frontend_run clang_frontend_run lld_macho_run compiler_engine_version; do
  grep -Fxq "_xtool_$entry" out/engine-exports.txt
done
LC_ALL=C sort out/engine-exports.txt > "$base/actual.txt"
LC_ALL=C sort "$base/apple-engine/mobile-exports.txt" > "$base/expected.txt"
diff -u "$base/expected.txt" "$base/actual.txt"
shasum -a 256 "$lib" | tee out/engine-sha256.txt
xcrun vtool -show-build "$lib" | grep -q 'platform IOS'
(cd "$base/package" && zip -q "$GITHUB_WORKSPACE/out/source-engine.zip" libXToolCompilerEngine.dylib)
echo SOURCE_ENGINE_LINK_PASS
