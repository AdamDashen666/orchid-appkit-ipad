#!/bin/bash
set -euo pipefail
mkdir -p out work
python3 editor/host.py work/Host.m
xcodebuild -version
sw_vers
xcrun simctl list devicetypes -j > work/types.json
xcrun simctl list runtimes -j > work/runtimes.json
xcrun simctl list devices available -j > work/available.json
python3 launch/device.py
device=$(cat work/device.txt)
xcrun simctl boot "$device"
xcrun simctl bootstatus "$device" -b
bash launch/entry.sh iphonesimulator
app=work/entry-iphonesimulator/Payload/MacProbe.app
xcrun simctl install "$device" "$app"
xcrun simctl launch --stderr="$PWD/out/entry.log" "$device" org.localtest.macprobe.entry || true
sleep 6
cat out/entry.log
xcrun simctl io "$device" screenshot out/entry.png
grep -q 'LAB_ENTRY loaded framework' out/entry.log
grep -q 'LAB_ENTRY selected principal LocalStudioApplication' out/entry.log
grep -q 'LAB_ENTRY WINDOW_READY' out/entry.log
echo ENTRY_FRAMEWORK_PASS
bash launch/entry.sh iphoneos
