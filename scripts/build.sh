#!/bin/bash
set -euo pipefail
sdk=$1
platform=ios
target=arm64-apple-ios17.0
if [[ "$sdk" = iphonesimulator ]]; then platform=iossimulator; target+=-simulator; fi
version=$(xcrun --sdk "$sdk" --show-sdk-version)
base=work/$sdk
app=$base/Payload/MacProbe.app
fw=$app/Frameworks/AppKitShim.framework
mkdir -p "$fw" out
xcrun --sdk macosx clang -arch arm64 -mmacosx-version-min=14.0 -fobjc-arc -framework AppKit -framework Foundation -framework QuartzCore -framework CoreGraphics -Wl,-headerpad_max_install_names Probe.m -o "$base/MacProbe-mac"
otool -L "$base/MacProbe-mac" | tee "out/$sdk-mac.txt"
xcrun --sdk "$sdk" clang -target "$target" -dynamiclib -fobjc-arc -install_name @rpath/AppKitShim.framework/AppKitShim -framework UIKit -framework QuartzCore -framework CoreGraphics -framework Foundation -framework GameController -framework Metal reference/shim/overrides/AppKit.m -o "$fw/AppKitShim"
python3 scripts/layout.py "$app" "$sdk"
bin=$app/MacProbe
python3 scripts/retag.py "$base/MacProbe-mac" "$bin" "$platform" "$version"
chmod +x "$bin"
python3 scripts/paths.py "$bin"
xcrun vtool -show-build "$bin" | tee "out/$sdk-platform.txt"
otool -L "$bin" | tee "out/$sdk-load.txt"
nm -um "$bin" > "out/$sdk-imports.txt"
nm -gUj "$fw/AppKitShim" > "out/$sdk-exports.txt"
cp "$base/MacProbe-mac" "out/$sdk-MacProbe-mac"
codesign --force --sign - "$fw"
codesign --force --sign - "$app"
codesign --verify --deep --strict --verbose=2 "$app"
if [[ "$sdk" = iphoneos ]]; then
  (cd "$base" && /usr/bin/zip -qry ../../out/MacProbe-resign.ipa Payload)
  unzip -t out/MacProbe-resign.ipa
fi
