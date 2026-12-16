#!/bin/bash
set -euo pipefail
xcrun simctl list devicetypes -j > work/types.json
xcrun simctl list runtimes -j > work/runtimes.json
xcrun simctl list devices available -j > work/available.json
python3 launch/device.py
device=$(cat work/device.txt)
xcrun simctl boot "$device"
xcrun simctl bootstatus "$device" -b
for mode in missing swift; do
    app=work/iphonesimulator/Payload/MacProbe.app
    if [[ "$mode" == missing ]]; then app=work/Missing.app; fi
    xcrun simctl install "$device" "$app"
    xcrun simctl launch --stderr="$PWD/out/$mode.log" "$device" "org.localtest.macprobe.$mode" || true
    sleep 5
    cat "out/$mode.log" || true
    xcrun simctl io "$device" screenshot "out/$mode.png"
done
if ! grep -q STUDIO_SWIFT_READY out/swift.log; then
    xcrun simctl spawn "$device" log show --last 3m --style compact --predicate 'process == "MacProbe"' | tail -120 > out/issues.log || true
    tail -25 out/issues.log || true
    exit 1
fi
grep -q "IndexPathV6AppKit" out/missing.log
if grep -E "implemented in both|SHIM MISSING|unrecognized selector" out/swift.log; then exit 1; fi
sed 's|../editor/EditorUI.swift|../cocoa/SwiftUIControl.swift|' editor/project.rb > work/Browser.rb
ruby work/Browser.rb
status=0
xcodebuild test -project work/EditorChecks.xcodeproj -scheme EditorChecks -destination "platform=iOS Simulator,id=$device" -derivedDataPath work/Derived -parallel-testing-enabled NO -only-testing:OrchidUITests/BrowserUI -resultBundlePath work/Tests.xcresult > out/ui.log 2>&1 || status=$?
tail -35 out/ui.log
xcrun xcresulttool export attachments --path work/Tests.xcresult --output-path work/attachments || true
python3 - <<'PY'
import json,shutil
from pathlib import Path
p=Path("work/attachments")
if (p/"manifest.json").exists():
    for test in json.loads((p/"manifest.json").read_bytes()):
        for item in test.get("attachments",[]):
            if "Search" in item.get("suggestedHumanReadableName",""):
                shutil.copyfile(p/item["exportedFileName"],"out/Search.png")
PY
test "$status" -eq 0
grep -q 'SWIFT_TOUCH_PASS' out/ui.log
