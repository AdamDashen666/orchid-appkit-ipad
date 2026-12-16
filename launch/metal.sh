#!/bin/bash
# Optional comparison of two metallib build targets on the same CI simulator.
set -euo pipefail
device=$(cat work/device.txt)
bash scripts/build.sh iphonesimulator > out/metal-build.log 2>&1
app=work/iphonesimulator/Payload/MacProbe.app
xcrun --sdk macosx clang -arch arm64 -mmacosx-version-min=14.0 -fobjc-arc -framework AppKit -framework Foundation -framework Metal -framework QuartzCore -framework CoreGraphics -Wl,-headerpad_max_install_names reference/probe/macapp/main.m -o work/MacProbe-mac
python3 scripts/retag.py work/MacProbe-mac "$app/MacProbe" iossimulator "$(xcrun --sdk iphonesimulator --show-sdk-version)"
python3 scripts/paths.py "$app/MacProbe"
chmod +x "$app/MacProbe"
for sdk in macosx iphonesimulator; do
    id=org.localtest.macprobe.metal.$sdk
    plutil -replace CFBundleIdentifier -string "$id" "$app/Info.plist"
    if ! xcrun --sdk "$sdk" metal reference/probe/macapp/probe.metal -o "$app/probe.metallib"; then
        echo "$sdk no metal compiler"
        continue
    fi
    codesign -fs - "$app"
    xcrun simctl install "$device" "$app"
    xcrun simctl launch --stderr="$PWD/out/metal-$sdk.log" "$device" "$id" || true
    sleep 5
    cat "out/metal-$sdk.log" || true
    xcrun simctl io "$device" screenshot "out/metal-$sdk.png"
    xcrun simctl terminate "$device" "$id" || true
done
grep -q "Target OS is incompatible" out/metal-macosx.log
grep -q "PROBE pipeline OK" out/metal-iphonesimulator.log
bash scripts/build.sh iphoneos > out/device-build.log 2>&1
app=work/iphoneos/Payload/MacProbe.app
python3 scripts/retag.py work/MacProbe-mac "$app/MacProbe" ios "$(xcrun --sdk iphoneos --show-sdk-version)"
python3 scripts/paths.py "$app/MacProbe"
chmod +x "$app/MacProbe"
plutil -replace CFBundleIdentifier -string org.localtest.macprobe.metal.iphoneos "$app/Info.plist"
plutil -replace CFBundleDisplayName -string "Metal iPad" "$app/Info.plist"
plutil -replace CFBundleIdentifier -string org.localtest.macprobe.metal.iphoneos.appkitshim "$app/Frameworks/AppKitShim.framework/Info.plist"
codesign -fs - "$app/Frameworks/AppKitShim.framework"
xcrun --sdk iphoneos metal -mios-version-min=17.0 reference/probe/macapp/probe.metal -o "$app/probe.metallib"
test -s "$app/probe.metallib"
if cmp -s "$app/probe.metallib" work/iphonesimulator/Payload/MacProbe.app/probe.metallib; then echo "Expected different shader targets"; exit 1; fi
shasum -a 256 "$app/probe.metallib" work/iphonesimulator/Payload/MacProbe.app/probe.metallib
codesign -fs - "$app"
codesign --verify --deep --strict --verbose=2 "$app"
(cd work/iphoneos && zip -qry ../../out/Metal-iPad-resign.ipa Payload)
python3 scripts/check_ipa.py out/Metal-iPad-resign.ipa
echo METAL_IPHONEOS_PACKAGE_PASS
