#!/bin/bash
set -euo pipefail
mkdir -p work out
xcodebuild -version
test "$(uname -m)" = arm64
python3 editor/host.py work/Host.m
cat work/Host.m launch/DocumentShim.m cocoa/Views.m > work/FullHost.m
xcrun --sdk macosx swiftc -target arm64-apple-macos14.0 -parse-as-library -swift-version 5 -Onone -Xlinker -headerpad_max_install_names cocoa/Browser.swift -o work/MacProbe-mac
nm -um work/MacProbe-mac > out/mac-undefined.txt
grep 'from AppKit' out/mac-undefined.txt
otool -L work/MacProbe-mac | tee out/mac-load.txt
cp work/MacProbe-mac out/Swift-mac
python3 - <<'PY'
import subprocess
from pathlib import Path
with open('out/mac-swift.log','wb') as f:
    try:r=subprocess.run(['work/MacProbe-mac','--mac-test'],stdout=f,stderr=subprocess.STDOUT,timeout=15)
    except subprocess.TimeoutExpired:r=None
s=Path("out/mac-swift.log").read_text(errors='replace')
print(s)
assert 'STUDIO_SWIFT_READY' in s
PY
for sdk in iphonesimulator iphoneos; do
    base=work/$sdk
    app=$base/Payload/MacProbe.app
    fw=$app/Frameworks/AppKitShim.framework
    mkdir -p "$fw"
    platform=ios
    triple=arm64-apple-ios17.0
    if [[ "$sdk" == iphonesimulator ]]; then platform=iossimulator; triple+=-simulator; fi
    targetSDK=$(xcrun --sdk "$sdk" --show-sdk-path)
    python3 scripts/layout.py "$app" "$sdk"
    plutil -replace CFBundleIdentifier -string org.localtest.macprobe.swift "$app/Info.plist"
    plutil -replace CFBundleDisplayName -string "Studio Swift" "$app/Info.plist"
    plutil -replace CFBundleIdentifier -string org.localtest.macprobe.swift.appkitshim "$fw/Info.plist"
    python3 scripts/retag.py work/MacProbe-mac "$app/MacProbe" "$platform" "$(xcrun --sdk "$sdk" --show-sdk-version)"
    python3 scripts/paths.py "$app/MacProbe"
    chmod +x "$app/MacProbe"
    nm -um "$app/MacProbe" > "out/$sdk-symbols.txt"
    otool -L "$app/MacProbe" | tee "out/$sdk-deps.txt"
    flags=(-target "$triple" -dynamiclib -install_name @rpath/AppKitShim.framework/AppKitShim -framework UIKit -framework QuartzCore -framework Foundation -framework Metal -framework GameController -framework CoreGraphics)
    # Keep the AppKit import names at link time. Only the uniquely named Objective-C
    # classes are registered, so the UIKit process never gains a second NSFont or NSColor.
    for type in Font Color; do
        flags+=(-Xlinker -alias -Xlinker "_OBJC_CLASS_\$_Studio$type" -Xlinker "_OBJC_CLASS_\$_NS$type")
    done
    # First link the same Objective-C bridge without the Swift extension to observe dyld.
    if [[ "$sdk" == iphonesimulator ]]; then
        xcrun --sdk "$sdk" clang -fobjc-arc "${flags[@]}" work/FullHost.m -o "$fw/AppKitShim"
        nm -gUj "$fw/AppKitShim" > out/objc-only.txt
        codesign -fs - "$fw"
        codesign -fs - "$app"
        cp -R "$app" work/Missing.app
        plutil -replace CFBundleIdentifier -string org.localtest.macprobe.missing work/Missing.app/Info.plist
        codesign -fs - work/Missing.app
    fi
    xcrun swiftc -target "$triple" -sdk "$targetSDK" -swift-version 5 -module-name AppKit -parse-as-library -c cocoa/IndexPath.swift -o "$base/IndexPath.o"
    nm -gUj "$base/IndexPath.o" | tee "out/$sdk-swift-exports.txt"
    xcrun --sdk "$sdk" clang -fobjc-arc "${flags[@]}" work/FullHost.m "$base/IndexPath.o" -L"$targetSDK/usr/lib/swift" -lswiftCore -o "$fw/AppKitShim"
    nm -gUj "$fw/AppKitShim" > "out/$sdk-exports.txt"
    codesign -fs - "$fw"
    codesign -fs - "$app"
    codesign --verify --deep --strict "$app"
    cp "$app/MacProbe" "out/$sdk-MacProbe"
done
(cd work/iphoneos && zip -qry ../../out/StudioSwift-resign.ipa Payload)
python3 scripts/compare_signing.py out/StudioSwift-resign.ipa
python3 cocoa/verify.py out
