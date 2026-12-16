#!/bin/bash
set -euo pipefail
device=$1
ref=work/OrchardDerived/Build/Products/Release-iphonesimulator/Orchard.app
bid=org.localtest.orchardreference
xcrun simctl install "$device" "$ref"
xcrun simctl launch --stderr="$PWD/out/reference-child.log" "$device" "$bid"
sleep 4
cat out/reference-child.log
xcrun simctl io "$device" screenshot out/reference-child.png
grep -q "ORCHID_CHILD_READY score=42" out/reference-child.log
xcrun simctl terminate "$device" "$bid"
echo REFERENCE_CHILD_PASS
