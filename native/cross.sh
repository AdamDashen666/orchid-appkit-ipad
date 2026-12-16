#!/bin/bash
# The apps in this workflow come entirely from Windows. Only XCTest and the anchor
# target are compiled by Apple tools on the Mac.
set -euo pipefail
mkdir -p work out
test "$(uname -m)" = arm64
xcodebuild -version
python3 native/windows_pair.py products
xcrun simctl list devicetypes -j > work/types.json
xcrun simctl list runtimes -j > work/runtimes.json
xcrun simctl list devices available -j > work/available.json
python3 launch/device.py
id=$(cat work/device.txt)
xcrun simctl boot "$id"
xcrun simctl bootstatus "$id" -b
ruby editor/project.rb
options=(-project work/EditorChecks.xcodeproj -scheme EditorChecks -destination "platform=iOS Simulator,id=$id" -derivedDataPath work/Derived -parallel-testing-enabled NO 'SWIFT_ACTIVE_COMPILATION_CONDITIONS=ORCHID_CROSS')
xcodebuild build-for-testing "${options[@]}" > out/harness.log 2>&1 || { tail -55 out/harness.log; exit 1; }
status=0
for case in OrchardC OrchardSwift PulseSwift Updated; do
  product=Orchard
  selector=OrchardChildUI/testWindowsOrchard
  if [[ "$case" == PulseSwift ]]; then product=Pulse; selector=OrchardChildUI/testWindowsWater; fi
  if [[ "$case" == Updated ]]; then selector=RebuiltChildUI/testEditedProgram; fi
  root=work/$case
  mkdir -p "$root/device" "$root/sim"
  folder=$root/device/Payload/$product.app
  archive=products/device/$case-resign.ipa
  unzip -qo "$archive" -d "$root/device"
  if codesign --verify --strict --deep --verbose=4 "$folder" > "out/$case.sign.log" 2>&1; then
    echo "DEVICE_STRICT_PASS $(shasum -a 256 "$archive" | awk '{print $1}')" >> "out/$case.sign.log"
  else
    status=1
    echo "Apple signature check did not pass. Continue independent simulator test."
  fi
  cat "out/$case.sign.log"
  unzip -qo "products/sim/$case.sim.zip" -d "$root/sim"
  app=$root/sim/Payload/$product.app
  codesign -fs - "$app"
  codesign --verify --strict --deep "$app"
  xcrun vtool -show-build "$app/$product" | tee "out/$case.target.txt"
  cp "$app/$product" "out/$case.sim.bin"
  xcrun simctl install "$id" "$app"
  xcodebuild test-without-building "${options[@]}" -only-testing:OrchidUITests/"$selector" -resultBundlePath "work/$case.xcresult" > "out/$case.log" 2>&1 || status=1
  tail -30 "out/$case.log"
  xcrun xcresulttool export attachments --path "work/$case.xcresult" --output-path "work/$case-images" || true
  python3 - "$case" <<'PY'
import json,sys,shutil
from pathlib import Path
label=sys.argv[1]
root=Path('work',label+'-images')
if (root/'manifest.json').exists():
    for test in json.loads((root/'manifest.json').read_bytes()):
        for obj in test.get('attachments',[]):
            filename=obj.get('suggestedHumanReadableName','')
            if any(k in filename for k in ('Updated-52','Orchid-49','Orchid-Water')):
                shutil.copyfile(root/obj['exportedFileName'],Path('out',label+'.png'))
PY
done
python3 native/windows_pair.py products --mac out | tee out/verify.log
exit "$status"
