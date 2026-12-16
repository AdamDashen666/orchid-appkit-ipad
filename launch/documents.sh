#!/bin/bash
set -euo pipefail
device=$(cat work/device.txt)
for mode in docMissing doc; do
    bash launch/entry.sh iphonesimulator "$mode"
    app=work/$mode-iphonesimulator/Payload/MacProbe.app
    kit=$app/Frameworks/StudioKit.framework/StudioKit
    nm -um "$kit" | grep 'NSDocument' > "out/doc-imports-$mode.txt"
    nm -gjU "$app/Frameworks/AppKitShim.framework/AppKitShim" > "out/doc-exports-$mode.txt"
    xcrun simctl install "$device" "$app"
    xcrun simctl launch --stderr="$PWD/out/$mode.log" "$device" "org.localtest.macprobe.$mode" || true
    sleep 5
    cat "out/$mode.log"
    if [[ "$mode" == doc ]]; then
        xcrun simctl io "$device" screenshot out/document.png
        grep -q "DOCUMENT_READ_PASS Trip.swift windows=1" out/doc.log
        grep -q "DOCUMENT_REUSE_PASS" out/doc.log
        grep -q "DOCUMENT_BOUNDARY_PASS" out/doc.log
        data=$(xcrun simctl get_app_container "$device" org.localtest.macprobe.doc data)
        cp "$data/Documents/Trip.swift" out/
    fi
done
grep -q 'NSDocument' out/docMissing.log
grep -q "LAB_ENTRY unavailable" out/docMissing.log
diff out/doc-imports-docMissing.txt out/doc-imports-doc.txt
bash launch/entry.sh iphoneos doc
echo DOCUMENT_CONVERSION_PASS
