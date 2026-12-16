#!/bin/bash
# Install only our generated iOS simulator product using the host's regular simctl.
set -euo pipefail
device=$1
docs=$2
for name in Orchard-01.ipa Orchard-02.ipa Orchard-03.ipa Orchard-03.sim.zip; do
    cp "$docs/$name" out/
done
cp "$docs/Orchard-01.sim.zip" out/Orchard.sim.zip
if [[ -f "$docs/Orchard-04.ipa" ]]; then
    cp "$docs/Orchard-04.ipa" "$docs/Orchard-04.sim.zip" out/
fi
cp "$docs/Orchard-01/Score.swift" out/Updated.swift
python3 native/check_export.py out
for mode in sim device; do
    dir="work/child-$mode"
    mkdir -p "$dir"
    file=out/Orchard.sim.zip
    if [[ "$mode" == device ]]; then file=out/Orchard-01.ipa; fi
    unzip -qo "$file" -d "$dir"
    app="$dir/Payload/Orchard.app"
    xcrun vtool -show-build "$app/Orchard" | tee "out/child-$mode-platform.txt"
    otool -L "$app/Orchard" | tee "out/child-$mode-deps.txt"
    nm -gU "$app/Orchard" | tee "out/child-$mode-symbols.txt"
    codesign -fs - "$app"
    codesign --verify --deep --strict --verbose=2 "$app"
    if [[ "$mode" == device ]]; then
        (cd "$dir" && zip -qry - Payload) > out/Orchard-resign.ipa
        python3 scripts/compare_signing.py out/Orchard-resign.ipa
        continue
    fi
    xcrun simctl install "$device" "$app"
    xcrun simctl launch --stderr="$PWD/out/child.log" "$device" org.localtest.orchidchild
    sleep 4
    cat out/child.log
    xcrun simctl io "$device" screenshot out/child.png
    grep -q "ORCHID_CHILD_READY score=42" out/child.log
done
echo INTEGRATED_CHILD_PASS
