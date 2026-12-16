#!/bin/bash
set -euo pipefail
echo 'int main(void){ return 0; }' > work/control.c
echo 'import Foundation
let tool = Process()' > work/process.swift
echo 'import Foundation
let s = "Swift on iPad"' > work/base.swift
echo 'import AppKit
let window = NSWindow()' > work/window.swift
for sdk in macosx iphoneos; do
  target=arm64-apple-ios17.0
  if [[ "$sdk" = macosx ]]; then target=arm64-apple-macos14.0; fi
  for f in Foundation AppKit ServiceManagement; do
    if xcrun --sdk "$sdk" clang -target "$target" -framework "$f" work/control.c -o work/test; then echo "$sdk $f linked"; else echo "$sdk $f link failed"; fi
  done
  for file in base process window; do
    if xcrun --sdk "$sdk" swiftc -sdk "$(xcrun --sdk "$sdk" --show-sdk-path)" -target "$target" -typecheck "work/$file.swift"; then echo "$sdk $file typechecked"; else echo "$sdk $file typecheck failed"; fi
  done
done
