#!/bin/bash
# Compile upstream macOS Metal probe with the Mac SDK and prepare a separate iOS IPA.
set -euo pipefail
export T="$PWD/work/metal-original"
UDID=unused TEAM=unused IDENTITY=unused bash reference/probe/build.sh mac
app=work/metal/Payload/MacProbe.app
mkdir -p work/metal/Payload
cp -R work/iphoneos/Payload/MacProbe.app "$app"
plutil -replace CFBundleIdentifier -string org.localtest.macprobe.metal "$app/Info.plist"
plutil -replace CFBundleDisplayName -string "Metal Probe" "$app/Info.plist"
cp "$T/MacProbe.app/Contents/Resources/probe.metallib" "$app/"
# Link the same unmodified source explicitly to AppKit, avoiding the Cocoa umbrella.
xcrun --sdk macosx clang -arch arm64 -mmacosx-version-min=14.0 -fobjc-arc -framework AppKit -framework Foundation -framework Metal -framework QuartzCore -framework CoreGraphics -Wl,-headerpad_max_install_names reference/probe/macapp/main.m -o work/metal/MacProbe-mac
otool -L work/metal/MacProbe-mac
python3 scripts/retag.py work/metal/MacProbe-mac "$app/MacProbe" ios "$(xcrun --sdk iphoneos --show-sdk-version)"
python3 scripts/paths.py "$app/MacProbe"
otool -L "$app/MacProbe"
nm -um "$app/MacProbe" > out/metal-imports.txt
codesign -fs - "$app"
codesign --verify --deep --strict --verbose=2 "$app"
(cd work/metal && zip -qry ../../out/MetalProbe-resign.ipa Payload)
python3 scripts/check_ipa.py out/MetalProbe-resign.ipa

