#!/bin/bash
set -euo pipefail
mkdir -p work out
test "$(uname -m)" = arm64
xcodebuild -version | tee out/host.txt
ruby native/pulse.rb
python3 editor/host.py work/Host.m
cat work/Host.m launch/DocumentShim.m cocoa/Views.m navigator/Table.m > work/Combined.m
name=navigator
title="Studio Navigator"
product=StudioNavigator
define=-DORCHID_NAVIGATOR
if [[ "${ORCHID_RICH:-0}" == 1 ]]; then
    name=rich
    title="Studio Text"
    product=StudioText
    define=-DORCHID_RICH
    cat >> work/Combined.m <<'END'
@implementation NSTextView (StudioStorage)
- (NSTextStorage *)textStorage {return self.view.textStorage;}
- (NSLayoutManager *)layoutManager {return self.view.layoutManager;}
- (NSTextContainer *)textContainer {return self.view.textContainer;}
@end
END
fi
defines=("$define")
if [[ "${ORCHID_BINDINGS:-0}" == 1 ]]; then
    test "$name" == rich
    name=bindings
    title="Studio Inspector"
    product=StudioInspector
    defines+=(-DORCHID_BINDINGS)
    cat navigator/BindingBridge.m >> work/Combined.m
fi
xcrun --sdk macosx clang "${defines[@]}" -fobjc-arc -target arm64-apple-macos14.0 -Wl,-headerpad_max_install_names -framework AppKit -framework Foundation navigator/Browser.m editor/Project.m -o work/MacProbe-mac
nm -um work/MacProbe-mac > out/imports.txt
grep 'from AppKit' out/imports.txt
otool -L work/MacProbe-mac > out/desktop-loads.txt
cp work/MacProbe-mac out/Navigator-mac
python3 - <<'PY'
from pathlib import Path
import subprocess
with open('out/desktop.log','wb') as log:
    try: subprocess.run(['work/MacProbe-mac','--mac-test',str(Path('work/Pulse').resolve())],stdout=log,stderr=log,timeout=20)
    except subprocess.TimeoutExpired: pass
s=Path('out/desktop.log').read_text(errors='replace')
print(s)
assert 'NAV_OUTLINE_PASS' in s and 'NAV_TEXTKIT_PASS' in s
PY
# Forward only shared, public TextKit names used in the actual macOS client.
python3 - <<'PY'
from pathlib import Path
import re,os
base={'_NSFontAttributeName','_NSForegroundColorAttributeName','_NSParagraphStyleAttributeName'}
base.update('_OBJC_CLASS_$_'+n for n in ('NSTextContainer','NSLayoutManager','NSTextStorage','NSMutableParagraphStyle'))
if os.environ.get('ORCHID_RICH')=='1':
    base.update('_OBJC_CLASS_$_'+n for n in ('NSParagraphStyle','NSTextTab','NSTextList','NSTextAttachment','NSShadow'))
    base.update('_OBJC_METACLASS_$_'+n for n in ('NSLayoutManager','NSTextStorage'))
    base.update('_NS'+n+'AttributeName' for n in ('UnderlineStyle','UnderlineColor','Obliqueness','BaselineOffset','Shadow','BackgroundColor','Link','Attachment'))
    base.update(('_NSDocumentTypeDocumentAttribute','_NSRTFTextDocumentType','_NSTextListMarkerDisc'))
used=set(re.findall(r'(\S+) \(from AppKit\)',Path('out/imports.txt').read_text()))
names=sorted(base & used)
assert len(names)>=6,names
Path('out/forwarded.txt').write_text('\n'.join(names)+'\n')
PY
for sdk in iphonesimulator iphoneos; do
    base=work/$sdk
    app=$base/Payload/MacProbe.app
    fw=$app/Frameworks/AppKitShim.framework
    mkdir -p "$fw"
    platform=ios
    triple=arm64-apple-ios17.0
    if [[ "$sdk" == iphonesimulator ]]; then platform=iossimulator; triple+=-simulator; fi
    root=$(xcrun --sdk "$sdk" --show-sdk-path)
    python3 scripts/layout.py "$app" "$sdk"
    cp -R work/Pulse "$app/"
    plutil -replace CFBundleIdentifier -string "org.localtest.macprobe.$name" "$app/Info.plist"
    plutil -replace CFBundleDisplayName -string "$title" "$app/Info.plist"
    plutil -insert UISupportedInterfaceOrientations -json '["UIInterfaceOrientationPortrait","UIInterfaceOrientationPortraitUpsideDown","UIInterfaceOrientationLandscapeLeft","UIInterfaceOrientationLandscapeRight"]' "$app/Info.plist"
    plutil -replace UIRequiresFullScreen -bool false "$app/Info.plist"
    plutil -replace CFBundleIdentifier -string "org.localtest.macprobe.$name.appkitshim" "$fw/Info.plist"
    python3 scripts/retag.py work/MacProbe-mac "$app/MacProbe" "$platform" "$(xcrun --sdk "$sdk" --show-sdk-version)"
    python3 scripts/paths.py "$app/MacProbe"
    chmod +x "$app/MacProbe"
    otool -L "$app/MacProbe" | tee "out/$sdk-deps.txt"
    flags=(-target "$triple" -dynamiclib -install_name @rpath/AppKitShim.framework/AppKitShim -framework UIKit -framework QuartzCore -framework Foundation -framework Metal -framework GameController -framework CoreGraphics)
    for type in Font Color Image; do
        flags+=(-Xlinker -alias -Xlinker "_OBJC_CLASS_\$_Studio$type" -Xlinker "_OBJC_CLASS_\$_NS$type")
    done
    xcrun swiftc -target "$triple" -sdk "$root" -swift-version 5 -module-name AppKit -parse-as-library -c cocoa/IndexPath.swift -o "$base/IndexPath.o"
    xcrun --sdk "$sdk" clang -target "$triple" -fobjc-arc -c work/Combined.m -o "$base/Views.o"
    if [[ "$sdk" == iphonesimulator ]]; then
        xcrun --sdk "$sdk" clang "${flags[@]}" "$base/Views.o" -o "$fw/AppKitShim"
        codesign -fs - "$fw"
        cp -R "$app" work/NoText.app
        plutil -replace CFBundleIdentifier -string org.localtest.macprobe.notext work/NoText.app/Info.plist
        codesign -fs - work/NoText.app
    fi
    xcrun --sdk "$sdk" clang "${flags[@]}" "$base/Views.o" "$base/IndexPath.o" -L"$root/usr/lib/swift" -lswiftCore -Wl,-reexported_symbols_list,out/forwarded.txt -o "$fw/AppKitShim"
    nm -gUj "$fw/AppKitShim" > "out/$sdk-exports.txt"
    xcrun dyld_info -exports "$fw/AppKitShim" > "out/$sdk-dyld.txt"
    grep -E 'NSTextStorage|NSFontAttributeName|NSLayoutManager|NSOutlineView' "out/$sdk-dyld.txt"
    codesign -fs - "$fw"
    codesign -fs - "$app"
    codesign --verify --deep --strict "$app"
    cp "$app/MacProbe" "out/$sdk-MacProbe"
done
(cd work/iphoneos && zip -qry "../../out/$product-resign.ipa" Payload)
python3 scripts/compare_signing.py "out/$product-resign.ipa"
