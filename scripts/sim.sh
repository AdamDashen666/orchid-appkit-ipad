#!/bin/bash
set -euo pipefail
bash scripts/build.sh iphonesimulator
device=$(xcrun simctl list devices available -j | python3 -c 'import json,sys; ds=json.load(sys.stdin)["devices"]; print(next(d["udid"] for k in reversed(list(ds)) if "iOS" in k for d in ds[k] if "iPad Pro" in d["name"] and "(M4)" in d["name"]))')
echo "$device" | tee work/device.txt
xcrun simctl boot "$device"
xcrun simctl bootstatus "$device" -b
app=work/iphonesimulator/Payload/MacProbe.app
id=org.localtest.macprobe
xcrun simctl install "$device" "$app"
xcrun simctl launch --stdout="$PWD/out/probe.stdout" --stderr="$PWD/out/probe.stderr" "$device" "$id"
data=$(xcrun simctl get_app_container "$device" "$id" data)
for i in {1..20}; do
  if [[ -s "$data/Documents/probe.txt" ]]; then break; fi
  sleep 1
done
sleep 2
xcrun simctl io "$device" screenshot out/simulator.png
cat out/probe.stderr || true
cp "$data/Documents/probe.txt" out/marker.txt
grep APPKIT_WINDOW_READY out/marker.txt

