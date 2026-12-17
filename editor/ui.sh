#!/bin/bash
set -euo pipefail
device=$1
ruby editor/project.rb
xcodebuild -list -project work/EditorChecks.xcodeproj
status=0
conditions=()
build=$(/usr/libexec/PlistBuddy -c "Print CFBundleVersion" work/iphonesimulator/Payload/Orchid.app/Info.plist)
if [[ "$build" -lt 16 ]]; then
  conditions+=("SWIFT_ACTIVE_COMPILATION_CONDITIONS=ORCHID_LEGACY_REPLAY ORCHID_FLAT_FILES")
elif [[ "$build" -lt 18 ]]; then
  conditions+=("SWIFT_ACTIVE_COMPILATION_CONDITIONS=ORCHID_FLAT_FILES")
elif [[ "$build" -ge 27 ]]; then
  conditions+=("SWIFT_ACTIVE_COMPILATION_CONDITIONS=ORCHID_FILES_PANEL ORCHID_STUDIO_GRAPH ORCHID_COMPONENTS ORCHID_CLOSE_SHEET ORCHID_REFINED_CONSOLE")
elif [[ "$build" -ge 26 ]]; then
  conditions+=("SWIFT_ACTIVE_COMPILATION_CONDITIONS=ORCHID_FILES_PANEL ORCHID_STUDIO_GRAPH ORCHID_COMPONENTS ORCHID_CLOSE_SHEET")
elif [[ "$build" -ge 25 ]]; then
  conditions+=("SWIFT_ACTIVE_COMPILATION_CONDITIONS=ORCHID_FILES_PANEL ORCHID_STUDIO_GRAPH ORCHID_COMPONENTS")
elif [[ "$build" -ge 24 ]]; then
  conditions+=("SWIFT_ACTIVE_COMPILATION_CONDITIONS=ORCHID_FILES_PANEL ORCHID_STUDIO_GRAPH")
elif [[ "$build" -ge 20 ]]; then
  conditions+=("SWIFT_ACTIVE_COMPILATION_CONDITIONS=ORCHID_FILES_PANEL")
fi
xcodebuild test -project work/EditorChecks.xcodeproj -scheme EditorChecks -destination "platform=iOS Simulator,id=$device" -derivedDataPath work/Derived -parallel-testing-enabled NO -only-testing:OrchidUITests/EditorUI -resultBundlePath work/Tests.xcresult ${conditions[@]+"${conditions[@]}"} > out/ui.log 2>&1 || status=$?
grep -E 'ORCHID_|STATUS|^CONSOLE' out/ui.log | tail -45 || true
tail -55 out/ui.log
xcrun xcresulttool export attachments --path work/Tests.xcresult --output-path work/attachments || true
python3 editor/screens.py || true
xcrun simctl io "$device" screenshot out/after-ui.png
data=$(xcrun simctl get_app_container "$device" org.localtest.orchideditor data)
ls -la "$data/Documents"
if [[ "$build" -ge 25 ]]; then
  if [[ -f "$data/Documents/Orchid-components-01.json" ]]; then
    cp "$data/Documents/Orchid-components-01.json" out/components.json
    python3 scripts/verify_components.py out/components.json --simulator work/iphonesimulator/Payload/Orchid.app --reference out/component-reference.json || status=$?
  else
    echo "No component report captured"
    status=1
  fi
fi
xcrun simctl spawn "$device" log show --style compact --last 55m --predicate 'process == "Orchid" AND (eventMessage BEGINSWITH "ORCHID" OR eventMessage CONTAINS "SHIM MISSING")' > out/events.log || true
cat out/events.log
if [[ "$build" -ge 24 ]]; then
  python3 editor/studio_records.py out --capture "$data" --negative || status=$?
fi
if [[ "$status" != 0 ]]; then
  xcrun simctl spawn "$device" log show --style compact --last 4m --predicate 'process == "Orchid" OR process == "com.apple.WebKit.WebContent"' | tail -350 > out/failure.log || true
  exit "$status"
fi
python3 - "$data/Documents" <<'PY'
import sys
from pathlib import Path
root=Path(sys.argv[1])
from hashlib import sha256
first=(root/"TrailStats-01.wasm").read_bytes()
second=(root/"TrailStats-02.wasm").read_bytes()
assert first==second and first.startswith(b"\0asm\x01\0\0\0") and len(first)>10000
(Path("out")/"TrailStats-01.wasm").write_bytes(first)
print("EXPORT_PAIR_MATCH",len(first),sha256(first).hexdigest())
for name, expected in [("Draft-01.swift",b"let value = 42\nprint(value)"),("Draft-02.swift",b"let value ="),("Draft-03.swift",b"let left = 1"),("Draft-04.swift",b"let right = 2")]:
    content=(root/name).read_bytes()
    print(name,repr(content))
    assert content==expected
    (Path("out")/name).write_bytes(content)
PY
node editor/compiler/replay.mjs out | tee out/export-replay.log
bash native/child.sh "$device" "$data/Documents" | tee out/native-tests.log
bash native/pulse-sim.sh "$device" "$data/Documents" | tee out/pulse-tests.log
xcodebuild test-without-building -project work/EditorChecks.xcodeproj -scheme EditorChecks -destination "platform=iOS Simulator,id=$device" -derivedDataPath work/Derived -parallel-testing-enabled NO -only-testing:OrchidUITests/OrchardChildUI -resultBundlePath work/Child.xcresult > out/child-ui.log 2>&1 || status=$?
tail -38 out/child-ui.log
xcrun xcresulttool export attachments --path work/Child.xcresult --output-path work/child-attachments || true
python3 editor/screens.py work/child-attachments || true
if [[ "$status" != 0 ]]; then exit "$status"; fi
for mode in sim device; do
  dir="work/edited-$mode"
  mkdir -p "$dir"
  file=out/Orchard-03.sim.zip
  if [[ "$mode" == device ]]; then file=out/Orchard-03.ipa; fi
  unzip -qo "$file" -d "$dir"
  app="$dir/Payload/Orchard.app"
  codesign -fs - "$app"
  codesign --verify --deep --strict --verbose=2 "$app"
  if [[ "$mode" == device ]]; then
      (cd "$dir" && zip -qry - Payload) > out/Updated-resign.ipa
      python3 scripts/compare_signing.py out/Updated-resign.ipa
  else
      xcrun simctl install "$device" "$app"
  fi
done
xcodebuild test-without-building -project work/EditorChecks.xcodeproj -scheme EditorChecks -destination "platform=iOS Simulator,id=$device" -derivedDataPath work/Derived -parallel-testing-enabled NO -only-testing:OrchidUITests/RebuiltChildUI -resultBundlePath work/Rebuilt.xcresult > out/rebuilt-ui.log 2>&1 || status=$?
tail -30 out/rebuilt-ui.log
xcrun xcresulttool export attachments --path work/Rebuilt.xcresult --output-path work/rebuilt-attachments || true
python3 editor/screens.py work/rebuilt-attachments || true
exit "$status"
