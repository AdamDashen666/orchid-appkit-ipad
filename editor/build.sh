#!/bin/bash
set -euo pipefail
mkdir -p work out
mac=work/Orchid.app/Contents/MacOS
mkdir -p "$mac" work/Orchid.app/Contents/Resources
python3 editor/host.py work/Host.m
cat cocoa/Views.m navigator/Table.m editor/OpenPanel.m >> work/Host.m
macsdk=$(xcrun --sdk macosx --show-sdk-path)
xcrun --sdk macosx clang -target arm64-apple-macos14.0 -fobjc-arc native/TestConsole.m -framework Foundation -o work/TestConsole
work/TestConsole | tee out/console-tests.txt
for name in Workspace Editor Runner Project Collection FileIndex Sidebar Import Selection; do
  xcrun --sdk macosx clang -target arm64-apple-macos14.0 -fobjc-arc -c "editor/$name.m" -o "work/$name.o"
done
xcrun --sdk macosx clang -target arm64-apple-macos14.0 -fobjc-arc editor/TestFiles.m work/Workspace.o work/Project.o work/Collection.o -framework Foundation -o work/TestFiles
work/TestFiles
xcrun --sdk macosx clang -target arm64-apple-macos14.0 -fobjc-arc editor/TestIndex.m work/FileIndex.o -framework Foundation -o work/TestIndex
work/TestIndex
xcrun swiftc -target arm64-apple-macos14.0 -sdk "$macsdk" -parse-as-library editor/Metrics.swift work/Editor.o work/Workspace.o work/Runner.o work/Project.o work/Collection.o work/Sidebar.o work/FileIndex.o work/Import.o work/Selection.o -framework WebKit -framework AppKit -framework Foundation -Xlinker -headerpad_max_install_names -Xlinker -force_load -Xlinker work/syntax/macosx/parser.a -o "$mac/Orchid"
cp "$mac/Orchid" work/MacProbe-mac
cp work/syntax/macosx/SwiftSyntax-LICENSE.txt work/Orchid.app/Contents/Resources/
cp -R work/Compiler work/Template work/Expedition work/Orchid.app/Contents/Resources/
python3 editor/layout.py macosx
codesign --force --sign - work/Orchid.app
otool -L work/MacProbe-mac | tee out/mac-load.txt
nm -um work/MacProbe-mac > out/mac-imports.txt
mkdir -p work/icons
xcrun --sdk macosx swift editor/Icon.swift work/icons
for sdk in iphonesimulator iphoneos; do
  base=work/$sdk
  app=$base/Payload/Orchid.app
  fw=$app/Frameworks/AppKitShim.framework
  mkdir -p "$fw"
  platform=ios
  minimum=17.0
  if [[ "${ORCHID_STUDIO:-}" = 1 ]]; then minimum=18.0; fi
  target="arm64-apple-ios$minimum"
  if [[ "$sdk" = iphonesimulator ]]; then target+=-simulator; platform=iossimulator; fi
  aliases=()
  for name in Font Color Image; do
    aliases+=(-Xlinker -alias -Xlinker "_OBJC_CLASS_\$_Studio$name" -Xlinker "_OBJC_CLASS_\$_NS$name")
  done
  if [[ "${ORCHID_STUDIO:-}" = 1 ]]; then
    aliases+=(-DORCHID_STUDIO=1)
    ditto "work/studio/$sdk" "$app"
    codesign --verify --strict "$app/Frameworks/OrchidPlan.framework"
  fi
  xcrun --sdk "$sdk" clang "${aliases[@]}" -fobjc-arc -target "$target" -dynamiclib -install_name @rpath/AppKitShim.framework/AppKitShim -framework UIKit -framework UniformTypeIdentifiers -framework QuartzCore -framework Foundation -framework Metal -framework CoreGraphics -framework GameController work/Host.m native/Build.m native/Archive.m -lz -o "$fw/AppKitShim"
  mkdir -p "$app/Native"
  python3 native/layout.py "$app/Native" "$sdk" --editor --standard
  cc="$app/Frameworks/OrcCC.framework"
  python3 native/engine.py "$sdk" "$cc"
  chmod +x "$cc/OrcCC"
  install_name_tool -id @rpath/OrcCC.framework/OrcCC "$cc/OrcCC"
  otool -L "$cc/OrcCC" > "out/$sdk-engine.txt"
  codesign -fs - "$cc"
  cp work/syntax/macosx/SwiftSyntax-LICENSE.txt "$app/"
  cp work/icons/*.png "$app/"
  cp -R work/Compiler work/Template work/Expedition "$app/"
  python3 editor/layout.py "$sdk"
  python3 scripts/retag.py work/MacProbe-mac "$app/MacProbe" "$platform" "$(xcrun --sdk "$sdk" --show-sdk-version)" "$minimum"
  python3 scripts/paths.py "$app/MacProbe"
  mv "$app/MacProbe" "$app/Orchid"
  chmod +x "$app/Orchid"
  xcrun vtool -show-build "$app/Orchid" | tee "out/$sdk-platform.txt"
  otool -L "$app/Orchid" | tee "out/$sdk-load.txt"
  nm -um "$app/Orchid" > "out/$sdk-imports.txt"
  nm -gUj "$fw/AppKitShim" > "out/$sdk-exports.txt"
  python3 editor/symbols.py "$sdk"
  codesign -fs - "$fw"
  codesign -fs - "$app"
  codesign --verify --deep --strict --verbose=2 "$app"
done
(cd work/iphoneos && zip -qry ../../out/Orchid-resign.ipa Payload)
unzip -t out/Orchid-resign.ipa
ditto -c -k --keepParent work/Orchid.app out/Orchid-mac.zip
python3 scripts/check_ipa.py out/Orchid-resign.ipa
