#!/bin/bash
set -euo pipefail
sdk=$1
root=work/native-$sdk
app=$root/Payload/OrchidNative.app
fw=$app/Frameworks/OrcCC.framework
triple=arm64-apple-ios17.0
if [[ "$sdk" = iphonesimulator ]]; then triple+=-simulator; fi
mkdir -p "$fw" out
python3 native/engine.py "$sdk" "$fw"
python3 native/layout.py "$app" "$sdk" --standard
chmod +x "$fw/OrcCC"
install_name_tool -id @rpath/OrcCC.framework/OrcCC "$fw/OrcCC"
xcrun vtool -show-build "$fw/OrcCC"
otool -L "$fw/OrcCC"
nm -gjU "$fw/OrcCC" | grep '^_xtool_'
xcrun --sdk "$sdk" clang -fobjc-arc -O1 -target "$triple" native/Host.m native/Build.m native/Archive.m -lz -F "$app/Frameworks" -framework OrcCC -framework UIKit -framework Foundation -Xlinker -rpath -Xlinker @executable_path/Frameworks -o "$app/OrchidNative"
otool -L "$app/OrchidNative"
codesign -fs - "$fw"
codesign -fs - "$app"
codesign --verify --strict --deep --verbose=2 "$app"
if [[ "$sdk" == iphoneos ]]; then
  (cd "$root" && zip -qry ../../out/OrchidNative-resign.ipa Payload)
  unzip -tq out/OrchidNative-resign.ipa
fi
