#!/bin/bash
set -euo pipefail
mkdir -p work out
bash nib/inspect.sh
bash nib/mac.sh sheets
experiments=(sheetMissing sheetPrincipal sheet)
bid=org.localtest.macprobe
if [[ "${ORCHID_RUNTIME_NIB:-0}" == 1 ]]; then
    bid=org.localtest.macprobe.archive
    experiments=(sheetMissing sheetPrincipal sheetBroken sheet)
    xcrun --sdk macosx clang -std=c17 -Wall -Wextra -Werror -O2 nib/TestRuntime.c -o work/TestRuntime
    work/TestRuntime work/MainMenu.nib | tee out/runtime-parser.log
    python3 - <<'PY'
from pathlib import Path
raw=Path('work/MainMenu.nib').read_bytes()
assert raw.count(b'openSample:')==1
Path('work/Broken.nib').write_bytes(raw.replace(b'openSample:',b'showSample:'))
PY
else
    python3 nib/menu.py work/MainMenu.nib out/MainMenu.plist
fi
if [[ "${ORCHID_MATCH_ALERT_STYLE:-0}" == 1 ]]; then
    experiments=(sheetSigned "${experiments[@]}")
fi
python3 editor/host.py work/Host.m
python3 nib/bridge.py
python3 - <<'PY'
from pathlib import Path
source=Path('work/MenuHost.m').read_text()
bridge=Path('launch/AlertBridge.m').read_text()
assert source.count(bridge)==1 and source.count('@implementation NSAlert')==1
assert 'NSAlertFirstButtonReturn' not in source
# The real editor bridge now includes sheets. Omit just that method for
# the negative control while retaining the same classes and menu reader.
start=bridge.index('- (void)beginSheetModalForWindow:')
end=bridge.index('@end',start)
assert bridge[end:].strip()=='@end'
missing=source.replace(bridge,bridge[:start]+bridge[end:])
assert 'beginSheetModalForWindow:' not in missing and 'ORCHID_MODAL_UNSUPPORTED abort' in missing
Path('work/MissingSheetHost.m').write_text(missing)
flag='#define ORCHID_MATCH_ALERT_STYLE 1\n'
if source.startswith(flag):
    assert source.count(flag)==1
    Path('work/SignedSheetHost.m').write_text(source[len(flag):])
PY
xcrun simctl list devicetypes -j > work/types.json
xcrun simctl list runtimes -j > work/runtimes.json
xcrun simctl list devices available -j > work/available.json
python3 launch/device.py
id=$(cat work/device.txt)
xcrun simctl bootstatus "$id" -b
for name in "${experiments[@]}"; do
    bash launch/entry.sh iphonesimulator "$name"
    app=work/$name-iphonesimulator/Payload/MacProbe.app
    xcrun simctl install "$id" "$app"
    xcrun simctl launch --stderr="$PWD/out/$name.log" "$id" "$bid.$name" || true
    for try in {1..20}; do
        if grep -qE 'ALERT_WINDOW_READY|ALERT_SHEET_UNAVAILABLE|ALERT_PRINCIPAL_REJECTED|RUNTIME_NIB_REJECTED' "out/$name.log"; then break; fi
        sleep 1
    done
    cat "out/$name.log"
    cp "$app/MacProbe" "out/$name-sim"
    cp "$app/Frameworks/StudioKit.framework/StudioKit" "out/$name-kit"
done
grep -q ALERT_SHEET_UNAVAILABLE out/sheetMissing.log
grep -q ALERT_PRINCIPAL_REJECTED out/sheetPrincipal.log
grep -q ALERT_WINDOW_READY out/sheet.log
grep -q 'ALERT_NO_IMPLICIT_ACCEPT -1001' out/sheet.log
if [[ "${ORCHID_MATCH_ALERT_STYLE:-0}" == 1 ]]; then
    grep -q 'ALERT_STYLE_RESULT Q Q Q 1' out/mac-menu.log
    grep -q 'ALERT_STYLE_RESULT q q Q 1' out/sheetSigned.log
    grep -q 'ALERT_STYLE_RESULT Q Q Q 1' out/sheet.log
fi
if [[ "${ORCHID_RUNTIME_NIB:-0}" == 1 ]]; then
    grep -q RUNTIME_NIB_REJECTED out/sheetBroken.log
    grep -q RUNTIME_NIB_DECODED out/sheet.log
    cp work/Broken.nib out/
    sed 's/org.localtest.macprobe.sheet/org.localtest.macprobe.archive.sheet/' launch/AlertUI.swift > work/AlertUI.swift
fi
bash launch/entry.sh iphoneos sheet
cp work/launcher/MacProbe-mac out/launcher-mac
cp work/kit/MacProbe-mac out/kit-mac
nm -um out/launcher-mac > out/launcher-imports.txt
nm -um out/kit-mac > out/kit-imports.txt
nm -gUj work/sheet-iphoneos/Payload/MacProbe.app/Frameworks/AppKitShim.framework/AppKitShim > out/iphoneos-exports.txt
if [[ -f work/AlertUI.swift ]]; then
    sed 's|../editor/EditorUI.swift|AlertUI.swift|' editor/project.rb > work/Sheet.rb
else
    sed 's|../editor/EditorUI.swift|../launch/AlertUI.swift|' editor/project.rb > work/Sheet.rb
fi
ruby work/Sheet.rb
status=0
xcodebuild test -project work/EditorChecks.xcodeproj -scheme EditorChecks -destination "platform=iOS Simulator,id=$id" -derivedDataPath work/Derived -parallel-testing-enabled NO -only-testing:OrchidUITests/AlertUI -resultBundlePath work/Sheets.xcresult > out/ui.log 2>&1 || status=$?
tail -42 out/ui.log
xcrun xcresulttool export attachments --path work/Sheets.xcresult --output-path work/attachments || true
python3 - <<'PY'
import json,shutil
from pathlib import Path
d=Path('work/attachments')
for case in json.loads((d/'manifest.json').read_bytes()):
    for item in case.get('attachments',[]):
        for key in ['Cancel-control','Open-control','Sheet-result','Preserve-control']:
            if key in item.get('suggestedHumanReadableName',''):
                shutil.copyfile(d/item['exportedFileName'],'out/'+key+'.png')
PY
test "$status" == 0
python3 launch/verify_sheets.py out
