#!/bin/bash
set -euo pipefail
xcrun simctl list devicetypes -j > work/types.json
xcrun simctl list runtimes -j > work/runtimes.json
xcrun simctl list devices available -j > work/available.json
python3 launch/device.py
id=$(cat work/device.txt)
xcrun simctl boot "$id"
xcrun simctl bootstatus "$id" -b
variant=navigator
if [[ "${ORCHID_RICH:-0}" == 1 ]]; then variant=rich; fi
if [[ "${ORCHID_BINDINGS:-0}" == 1 ]]; then variant=bindings; fi
for name in notext "$variant"; do
    app=work/iphonesimulator/Payload/MacProbe.app
    if [[ "$name" == notext ]]; then app=work/NoText.app; fi
    xcrun simctl install "$id" "$app"
    xcrun simctl launch --stderr="$PWD/out/$name.log" "$id" "org.localtest.macprobe.$name" || true
    sleep 5
    cat "out/$name.log" || true
    xcrun simctl io "$id" screenshot "out/$name.png"
done
if [[ "$variant" != navigator ]]; then cp "out/$variant.log" out/navigator.log; fi
if ! grep -q NAV_OUTLINE_PASS out/navigator.log; then
    xcrun simctl spawn "$id" log show --last 2m --style compact --predicate 'process == "MacProbe"' | tail -140 > out/failure.log || true
    tail -30 out/failure.log || true
    exit 1
fi
grep -q NAV_TEXTKIT_PASS out/navigator.log
grep -q 'Symbol not found' out/notext.log
python3 scripts/runtime_log.py out/navigator.log
sed 's|../editor/EditorUI.swift|../navigator/UI.swift|' editor/project.rb > work/Browser.rb
if [[ "$variant" != navigator ]]; then
    sed -i '' '/s\["SWIFT_VERSION"\]/a\
      s["SWIFT_ACTIVE_COMPILATION_CONDITIONS"]="ORCHID_RICH"
' work/Browser.rb
fi
if [[ "$variant" == bindings ]]; then
    sed -i '' 's/"ORCHID_RICH"/"ORCHID_RICH ORCHID_BINDINGS"/' work/Browser.rb
fi
ruby work/Browser.rb
status=0
xcodebuild test -project work/EditorChecks.xcodeproj -scheme EditorChecks -destination "platform=iOS Simulator,id=$id" -derivedDataPath work/Derived -parallel-testing-enabled NO -only-testing:OrchidUITests/OutlineUI -resultBundlePath work/Tests.xcresult > out/ui.log 2>&1 || status=$?
tail -40 out/ui.log
xcrun xcresulttool export attachments --path work/Tests.xcresult --output-path work/attachments || true
python3 - <<'PY'
import json,shutil
from pathlib import Path
p=Path("work/attachments")
if (p/"manifest.json").exists():
    for test in json.loads((p/"manifest.json").read_bytes()):
        for item in test.get("attachments",[]):
            for key in ("Portrait","Controls","Rich-Edit","Filtered"):
                if key in item.get("suggestedHumanReadableName",""):
                    shutil.copyfile(p/item["exportedFileName"],"out/"+key+".png")
PY
test "$status" -eq 0
grep -q NAV_INTERACTION_PASS out/ui.log
grep -q NAV_ROTATION_PASS out/ui.log
python3 navigator/verify.py out
