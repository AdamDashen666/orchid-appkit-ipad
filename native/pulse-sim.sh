#!/bin/bash
# Separate simulator installation uses the host. The app itself never loads the new executable.
set -euo pipefail
id=$1
docs=$2
cp "$docs/Pulse-01.ipa" "$docs/Pulse-01.sim.zip" out/
for mode in device reference sim; do
    dir=work/pulse-$mode
    app="$dir/Payload/Pulse.app"
    case $mode in
      device) unzip -qo out/Pulse-01.ipa -d "$dir";;
      reference) app=work/PulseDerived/Build/Products/Release-iphonesimulator/Pulse.app;;
      sim) unzip -qo out/Pulse-01.sim.zip -d "$dir";;
    esac
    xcrun vtool -show-build "$app/Pulse" | tee "out/pulse-$mode-platform.txt"
    otool -L "$app/Pulse" | tee "out/pulse-$mode-libraries.txt"
    nm -um "$app/Pulse" > "out/pulse-$mode-imports.txt"
    codesign -fs - "$app"
    codesign --verify --strict --deep "$app"
    if [[ "$mode" == device ]]; then
        (cd "$dir" && zip -qry - Payload) > out/Pulse-resign.ipa
        python3 scripts/compare_signing.py out/Pulse-resign.ipa
        continue
    fi
    bundle=org.localtest.orchidchild.pulse
    if [[ "$mode" == reference ]]; then bundle=org.localtest.pulsereference; fi
    xcrun simctl install "$id" "$app"
    xcrun simctl launch --stderr="$PWD/out/pulse-$mode.log" "$id" "$bundle" || true
    sleep 4
    cat "out/pulse-$mode.log"
    xcrun simctl io "$id" screenshot "out/pulse-$mode.png"
    grep -q 'PULSE_RENDERED cups=3' "out/pulse-$mode.log"
    grep -q 'PULSE_CHILD_READY' "out/pulse-$mode.log"
    xcrun simctl terminate "$id" "$bundle" || true
done
echo PULSE_LAUNCH_PASS
