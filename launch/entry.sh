#!/bin/bash
set -euo pipefail
sdk=$1
experiment=${2:-entry}
source=launch/StudioKit.m
launcher=launch/Main.m
host=work/Host.m
if [[ "$experiment" == menu* ]]; then
    source=nib/MenuKit.m
    if [[ "$experiment" == menu ]]; then host=work/MenuHost.m; fi
fi
if [[ "$experiment" == doc* ]]; then
    source=launch/DocumentKit.m
    if [[ "$experiment" == doc ]]; then
      cat work/Host.m launch/DocumentShim.m > work/HostDoc.m
      host=work/HostDoc.m
    fi
fi
if [[ "$experiment" == sheet* ]]; then
    source=launch/AlertKit.m
    launcher=launch/AlertMain.m
    host=work/MenuHost.m
    if [[ "$experiment" == sheetMissing ]]; then host=work/MissingSheetHost.m; fi
    if [[ "$experiment" == sheetSigned ]]; then host=work/SignedSheetHost.m; fi
fi
platform=ios
triple=arm64-apple-ios17.0
if [[ "$sdk" = iphonesimulator ]]; then platform=iossimulator; triple+=-simulator; fi
app=work/$experiment-$sdk/Payload/MacProbe.app
shim=$app/Frameworks/AppKitShim.framework
kit=$app/Frameworks/StudioKit.framework
mkdir -p "$shim" "$kit" work/launcher work/kit
xcrun --sdk "$sdk" clang -target "$triple" -dynamiclib -fobjc-arc -install_name @rpath/AppKitShim.framework/AppKitShim -framework UIKit -framework QuartzCore -framework CoreGraphics -framework Foundation -framework GameController -framework Metal "$host" -o "$shim/AppKitShim"
python3 scripts/layout.py "$app" "$sdk"
plutil -replace CFBundleIdentifier -string org.localtest.macprobe.entry.appkitshim "$shim/Info.plist"
cp "$shim/Info.plist" "$kit/Info.plist"
plutil -replace CFBundleIdentifier -string org.localtest.macprobe.studiokit "$kit/Info.plist"
plutil -replace CFBundleName -string StudioKit "$kit/Info.plist"
plutil -replace CFBundleExecutable -string StudioKit "$kit/Info.plist"
plutil -replace CFBundleDisplayName -string "Studio Entry" "$app/Info.plist"
plutil -insert NSPrincipalClass -string LocalStudioApplication "$app/Info.plist"
plutil -insert SHIMAppDelegate -string LocalStudioDelegate "$app/Info.plist"
plutil -replace CFBundleIdentifier -string "org.localtest.macprobe.$experiment" "$app/Info.plist"
if [[ "$experiment" == menu* ]]; then
  plutil -replace CFBundleDisplayName -string "Studio Menu" "$app/Info.plist"
  plutil -remove SHIMAppDelegate "$app/Info.plist"
  plutil -insert NSMainNibFile -string MainMenu "$app/Info.plist"
  cp work/MainMenu.nib "$app/"
  if [[ "$experiment" == menu ]]; then cp out/MainMenu.plist "$app/"; fi
fi
if [[ "$experiment" == sheet* ]]; then
  plutil -replace CFBundleDisplayName -string "Studio Sheets" "$app/Info.plist"
  plutil -remove SHIMAppDelegate "$app/Info.plist"
  plutil -insert NSMainNibFile -string MainMenu "$app/Info.plist"
  if [[ "$experiment" == sheetPrincipal ]]; then plutil -replace NSPrincipalClass -string NSObject "$app/Info.plist"; fi
  if [[ "${ORCHID_RUNTIME_NIB:-0}" == 1 ]]; then
    if [[ "$experiment" == sheetBroken ]]; then
      cp work/Broken.nib "$app/MainMenu.nib"
    else
      cp work/MainMenu.nib "$app/"
    fi
    plutil -replace CFBundleDisplayName -string "Studio Archive" "$app/Info.plist"
    plutil -replace CFBundleIdentifier -string "org.localtest.macprobe.archive.$experiment" "$app/Info.plist"
  else
    cp work/MainMenu.nib out/MainMenu.plist "$app/"
  fi
fi
if [[ "$experiment" == doc* ]]; then
  plutil -replace CFBundleDisplayName -string "Studio Document" "$app/Info.plist"
  plutil -insert CFBundleDocumentTypes -json '[{"CFBundleTypeName":"Swift Source","CFBundleTypeRole":"Viewer","CFBundleTypeExtensions":["swift"],"LSItemContentTypes":["public.swift-source"],"NSDocumentClass":"LocalTextDocument"}]' "$app/Info.plist"
fi
flags=(-target arm64-apple-macos14.0 -fobjc-arc -framework AppKit -framework Foundation -Wl,-headerpad_max_install_names)
xcrun --sdk macosx clang "${flags[@]}" "$launcher" -o work/launcher/MacProbe-mac
xcrun --sdk macosx clang "${flags[@]}" -dynamiclib -install_name @rpath/StudioKit.framework/StudioKit "$source" -o work/kit/MacProbe-mac
for dir in launcher kit; do
  root=work/$dir
  python3 scripts/retag.py "$root/MacProbe-mac" "$root/MacProbe" "$platform" "$(xcrun --sdk "$sdk" --show-sdk-version)"
  python3 scripts/paths.py "$root/MacProbe"
  python3 - "$root" <<'PY'
from pathlib import Path
import hashlib,sys
sys.path.insert(0,"scripts")
from windows_replay import text_section
p=Path(sys.argv[1])
mac=text_section((p/"MacProbe-mac").read_bytes())
assert mac==text_section((p/"MacProbe").read_bytes())
print("CODE_MATCH",p,len(mac),hashlib.sha256(mac).hexdigest())
PY
  otool -L "$root/MacProbe"
  chmod +x "$root/MacProbe"
done
cp work/launcher/MacProbe "$app/"
cp work/kit/MacProbe "$kit/StudioKit"
codesign -fs - "$shim"
codesign -fs - "$kit"
codesign -fs - "$app"
codesign --verify --deep --strict "$app"
if [[ "$sdk" = iphoneos ]]; then
  name=StudioEntry
  if [[ "$experiment" == sheet ]]; then
    name=StudioSheets
    if [[ "${ORCHID_RUNTIME_NIB:-0}" == 1 ]]; then name=StudioArchive; fi
  fi
  if [[ "$experiment" == menu ]]; then name=StudioMenu; fi
  if [[ "$experiment" == doc ]]; then name=StudioDocument; fi
  (cd work/$experiment-iphoneos && zip -qry "../../out/$name-resign.ipa" Payload)
  python3 scripts/check_ipa.py "out/$name-resign.ipa"
  xcrun vtool -show-build "$kit/StudioKit"
  codesign -d --verbose=3 "$kit" 2>&1
fi
