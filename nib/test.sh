#!/bin/bash
set -eu -o pipefail
python3 nib/menu.py work/MainMenu.nib out/MainMenu.plist
python3 editor/host.py work/Host.m
python3 nib/bridge.py
xcrun simctl list devicetypes -j > work/types.json
xcrun simctl list runtimes -j > work/runtimes.json
xcrun simctl list devices available -j > work/available.json
python3 launch/device.py
device=$(cat work/device.txt)
xcrun simctl boot "$device"
xcrun simctl bootstatus "$device" -b
for mode in menuMissing menu; do
    bash launch/entry.sh iphonesimulator "$mode"
    app=work/$mode-iphonesimulator/Payload/MacProbe.app
    xcrun simctl install "$device" "$app"
    xcrun simctl launch --stderr="$PWD/out/$mode.log" "$device" "org.localtest.macprobe.$mode" || true
    sleep 5
    cat "out/$mode.log"
    xcrun simctl io "$device" screenshot "out/$mode.png"
    if [[ "$mode" == menu ]]; then
        grep -q MENU_LOADED out/menu.log
        grep -q MENU_CALLBACKS_PASS out/menu.log
        grep -q MENU_OUTLETS_PASS out/menu.log
    else
        grep -Fq 'delegate=(null)' out/menuMissing.log
        if grep -q MENU_CALLBACKS_PASS out/menuMissing.log; then exit 1; fi
    fi
done
bash launch/entry.sh iphoneos menu
cp work/launcher/MacProbe-mac out/launcher-mac
cp work/kit/MacProbe-mac out/kit-mac
echo MENU_IPADOS_SIMULATOR_PASS
