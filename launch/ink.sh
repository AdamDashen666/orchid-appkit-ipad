#!/bin/bash
set -euo pipefail
test "$(uname -m)" = arm64
test "$RUNNER_ENVIRONMENT" = github-hosted
mkdir -p work out/desktop out/mobile
xcodebuild -version | tee out/host.txt
xcrun --sdk macosx clang -arch arm64 -mmacosx-version-min=14.0 -fobjc-arc \
  -Wl,-headerpad_max_install_names -framework Foundation -framework CoreGraphics -framework AppKit \
  launch/Ink.m -o work/MacProbe-mac
cp work/MacProbe-mac out/
xcrun nm -um work/MacProbe-mac > out/imports.txt
# The AppKit client is built once and is never compiled against the mobile SDK.
for sdk in iphonesimulator iphoneos; do
  target=arm64-apple-ios17.0
  platform=ios
  if [[ "$sdk" == iphonesimulator ]]; then
    target+=-simulator
    platform=iossimulator
  fi
  app=work/$sdk/Payload/MacProbe.app
  fw=$app/Frameworks/AppKitShim.framework
  mkdir -p "$fw"
  xcrun --sdk "$sdk" clang -fobjc-arc -target "$target" -dynamiclib -install_name @rpath/AppKitShim.framework/AppKitShim \
      -framework UIKit -framework QuartzCore -framework Foundation -framework CoreGraphics \
      launch/InkBridge.m launch/InkHost.m -o "$fw/AppKitShim"
  python3 -B scripts/layout.py "$app" "$sdk"
  plutil -replace CFBundleDisplayName -string "Orchid Ink" "$app/Info.plist"
  plutil -replace CFBundleIdentifier -string org.localtest.orchidink "$app/Info.plist"
  plutil -replace CFBundleIdentifier -string org.localtest.orchidink.appkitshim "$fw/Info.plist"
  python3 -B scripts/retag.py work/MacProbe-mac "$app/MacProbe" "$platform" "$(xcrun --sdk "$sdk" --show-sdk-version)"
  chmod +x "$app/MacProbe"
  python3 -B scripts/paths.py "$app/MacProbe"
  codesign -fs - "$fw"
  codesign -fs - "$app"
  codesign --verify --deep --strict "$app"
  xcrun nm -gUj "$fw/AppKitShim" > "out/$sdk-exports.txt"
  xcrun vtool -show-build "$app/MacProbe" | tee "out/$sdk-platform.txt"
  otool -L "$app/MacProbe" > "out/$sdk-load.txt"
  if [[ "$sdk" == iphoneos ]]; then
    (cd work/iphoneos && zip -qry ../../out/OrchidInk-resign.ipa Payload)
    python3 -B scripts/compare_signing.py out/OrchidInk-resign.ipa
  else
    cp "$app/MacProbe" out/MacProbe-sim
    cp "$fw/AppKitShim" out/AppKitShim-sim
  fi
done
work/MacProbe-mac --capture "$PWD/out/desktop" 2>&1 | tee out/desktop.log
sed 's|../editor/EditorUI.swift|../launch/InkUI.swift|' editor/project.rb > work/Ink.rb
ruby work/Ink.rb
python3 -u -B launch/run_ink.py
