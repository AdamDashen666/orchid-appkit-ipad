#!/bin/bash
set -euo pipefail
sdk=$1
target=arm64-apple-ios17.0
case "$sdk" in
  iphonesimulator) target+=-simulator ;;
  macosx) target=arm64-apple-macos14.0 ;;
  iphoneos) ;;
  *) exit 2 ;;
esac
dir="$PWD/work/syntax/$sdk"
if [[ -s "$dir/parser.a" ]]; then echo "Reusing $sdk"; exit 0; fi
mkdir -p "$dir"
root="$PWD/work/swift-syntax"
if [[ ! -d "$root" ]]; then git clone --quiet --depth 1 -b 600.0.1 https://github.com/swiftlang/swift-syntax.git "$root"; fi
test "$(git -C "$root" rev-parse HEAD)" = 0687f71944021d616d34d922343dcef086855920
cp "$root/LICENSE.txt" "$dir/SwiftSyntax-LICENSE.txt"
src="$root/Sources"
flags=(-swift-version 5 -sdk "$(xcrun --sdk "$sdk" --show-sdk-path)" -target "$target" -I "$src/_SwiftSyntaxCShims/include" -I "$dir" -parse-as-library -whole-module-optimization -Onone -gnone)
for module in SwiftSyntax509 SwiftSyntax510 SwiftSyntax600 SwiftSyntax SwiftDiagnostics SwiftBasicFormat SwiftParser SwiftParserDiagnostics; do
  echo "$sdk $module"
  folder="$src/$module"
  [[ -d "$folder" ]] || folder="$src/VersionMarkerModules/$module"
  find "$folder" -name '*.swift' ! -path '*.docc/*' | sort > "$dir/$module.files"
  files=()
  while IFS= read -r path; do files+=("$path"); done < "$dir/$module.files"
  xcrun swiftc "${flags[@]}" -module-name "$module" "${files[@]}" -emit-module -emit-module-path "$dir/$module.swiftmodule" -c -o "$dir/$module.o"
done
xcrun swiftc "${flags[@]}" -module-name LabParser -c editor/Parser.swift -o "$dir/LabParser.o"
xcrun libtool -static -o "$dir/parser.a" "$dir"/*.o
du -h "$dir/parser.a"
