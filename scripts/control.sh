#!/bin/bash
# A second, self-authored macOS control with a required ServiceManagement dependency.
set -euo pipefail
device=$1
app=work/control/MacProbe.app
mkdir -p work/control
cp -R work/iphonesimulator/Payload/MacProbe.app "$app"
plutil -replace CFBundleIdentifier -string org.localtest.macprobe.control "$app/Info.plist"
xcrun --sdk macosx clang -arch arm64 -mmacosx-version-min=14.0 -fobjc-arc -framework AppKit -framework Foundation -framework QuartzCore -framework CoreGraphics -DSERVICE_CONTROL -Wl,-needed_framework,ServiceManagement -Wl,-headerpad_max_install_names Probe.m -o work/control/MacProbe-mac
python3 scripts/retag.py work/control/MacProbe-mac "$app/MacProbe" iossimulator "$(xcrun --sdk iphonesimulator --show-sdk-version)"
python3 scripts/paths.py "$app/MacProbe"
otool -L "$app/MacProbe" | tee out/control-load.txt
grep ServiceManagement out/control-load.txt
codesign -fs - "$app"
xcrun simctl install "$device" "$app"
xcrun simctl launch --stdout="$PWD/out/control.stdout" --stderr="$PWD/out/control.stderr" "$device" org.localtest.macprobe.control || true
sleep 6
cat out/control.stderr || true
xcrun simctl spawn "$device" log show --last 25s --style compact --predicate 'process == "MacProbe" OR eventMessage CONTAINS "ServiceManagement.framework/ServiceManagement"' | tail -60 > out/control-system.log || true
python3 - <<'PY'
from pathlib import Path
for f in sorted((Path.home()/"Library/Logs/DiagnosticReports").glob("MacProbe*.ips")):
    for line in f.read_text().splitlines():
        if "Library not loaded" in line or "ServiceManagement.framework" in line: print(line[:1600])
PY

bash scripts/recheck.sh "$device"
