#!/bin/bash
set -euo pipefail
device=$1
app=work/control/MacProbe.app
fw=$app/Frameworks/ServiceProbe.framework
mkdir -p "$fw"
xcrun --sdk iphonesimulator clang -target arm64-apple-ios17.0-simulator -dynamiclib -fobjc-arc -framework Foundation -install_name @rpath/ServiceProbe.framework/ServiceProbe ServiceProbe.m -o "$fw/ServiceProbe"
cp "$app/Frameworks/AppKitShim.framework/Info.plist" "$fw/Info.plist"
plutil -replace CFBundleExecutable -string ServiceProbe "$fw/Info.plist"
plutil -replace CFBundleName -string ServiceProbe "$fw/Info.plist"
plutil -replace CFBundleIdentifier -string org.localtest.macprobe.control.service "$fw/Info.plist"
install_name_tool -change /System/Library/Frameworks/ServiceManagement.framework/ServiceManagement @rpath/ServiceProbe.framework/ServiceProbe "$app/MacProbe"
codesign -fs - "$fw"
codesign -fs - "$app"
codesign --verify --deep --strict "$app"
xcrun simctl install "$device" "$app"
xcrun simctl launch --stderr="$PWD/out/recheck.stderr" "$device" org.localtest.macprobe.control
sleep 5
cat out/recheck.stderr
grep -F 'CONTROL ServiceManagement is unavailable' out/recheck.stderr
grep -F APPKIT_WINDOW_READY out/recheck.stderr
