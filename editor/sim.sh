#!/bin/bash
set -euo pipefail
xcrun simctl list devicetypes -j > work/types.json
xcrun simctl list runtimes -j > work/runtimes.json
xcrun simctl list devices available -j > work/available.json
python3 editor/sim-profile.py
python3 launch/device.py
device=$(cat work/device.txt)
xcrun simctl boot "$device"
xcrun simctl bootstatus "$device" -b
bash native/reference-sim.sh "$device"
id=org.localtest.orchideditor
xcrun simctl install "$device" work/iphonesimulator/Payload/Orchid.app
xcrun simctl launch --stdout="$PWD/out/start.stdout" --stderr="$PWD/out/start.stderr" "$device" "$id" || true
for i in {1..20}; do
  if grep -q 'ORCHID READY' out/start.stderr; then break; fi
  sleep 1
done
sleep 3
xcrun simctl io "$device" screenshot out/editor.png
cat out/start.stderr
grep -q "ORCHID READY" out/start.stderr
xcrun simctl terminate "$device" "$id"
if [[ -e editor/ui.sh ]]; then bash editor/ui.sh "$device"; fi
