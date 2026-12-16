#!/bin/bash
set -euo pipefail
source native/rebuild/source.sh
prepareMac
if ! test -x "$gen/bin/clang-tblgen"; then
  cmake -S "$src/llvm-project/llvm" -B "$base/host" -G Ninja \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS_RELEASE="-O1 -DNDEBUG" \
    -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
    -DLLVM_ENABLE_PROJECTS=clang -DLLVM_TARGETS_TO_BUILD=AArch64 \
    -DLLVM_BUILD_TOOLS=OFF -DLLVM_BUILD_UTILS=OFF -DLLVM_INCLUDE_TESTS=OFF \
    -DCLANG_INCLUDE_TESTS=OFF -DLLVM_INCLUDE_BENCHMARKS=OFF \
    -DLLVM_INCLUDE_EXAMPLES=OFF -DLLVM_INCLUDE_DOCS=OFF \
    -DLLVM_ENABLE_LIBXML2=OFF -DLLVM_ENABLE_LIBEDIT=OFF -DLLVM_ENABLE_ZLIB=OFF -DLLVM_ENABLE_ZSTD=OFF \
    -DCLANG_ENABLE_ARCMT=OFF -DCLANG_ENABLE_STATIC_ANALYZER=OFF
  ninja -C "$base/host" -j 3 llvm-tblgen clang-tblgen
  mkdir -p "$gen/bin"
  cp "$base/host/bin/llvm-tblgen" "$base/host/bin/clang-tblgen" "$gen/bin/"
fi
checkGen
echo "HOST_TABLEGEN_PASS $llvmPin"
df -h .
