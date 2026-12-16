#!/bin/bash
set -euo pipefail
xcrun simctl list devicetypes -j > work/types.json
xcrun simctl list runtimes -j > work/runtimes.json
xcrun simctl list devices available -j > work/available.json
python3 launch/device.py
id=$(cat work/device.txt)
xcrun simctl boot "$id"
xcrun simctl bootstatus "$id" -b
if [[ -f work/OrchardDerived/Build/Products/Release-iphonesimulator/Orchard.app/Orchard ]]; then
  bash native/reference-sim.sh "$id"
fi
app=work/native-iphonesimulator/Payload/OrchidNative.app
bid=org.localtest.orchidnative
xcrun simctl install "$id" "$app"
tail_log() {
  cat out/compiler.stderr out/compiler.stdout || true
  xcrun simctl io "$id" screenshot out/builder.png || true
  xcrun simctl spawn "$id" log show --style compact --last 3m --predicate 'process == "OrchidNative" OR process == "Orchard"' | tail -250 > out/events.log || true
  find "$HOME/Library/Logs/DiagnosticReports" -maxdepth 1 -name 'OrchidNative*.ips' -exec cp {} out/ \; || true
}
trap tail_log EXIT
xcrun simctl launch --stdout="$PWD/out/compiler.stdout" --stderr="$PWD/out/compiler.stderr" "$id" "$bid" || true
dir=$(xcrun simctl get_app_container "$id" "$bid" data)/Documents
for i in {1..60}; do
  if [[ -s "$dir/result.txt" ]]; then break; fi
  if grep -q 'Library not loaded\|Symbol not found' out/compiler.stderr; then break; fi
  sleep 1
done
find "$dir" -type f -maxdepth 6 -print
for target in sim device; do
  mkdir -p "out/$target"
  for f in "$dir"/*/"$target"/*.o; do
    if [[ -f "$f" ]]; then
      nm -um "$f"
      xcrun vtool -show-build "$f"
      cp "$f" "out/$target/"
    fi
  done
done
tail_log
if [[ -f "$dir/multi.log" ]]; then cp "$dir/multi.log" out/; cat out/multi.log; fi
grep -q ARM64_BUILD_PASS "$dir/result.txt"
grep -Fq 'which is different from target platform' out/compiler.stderr
grep -Eq 'CROSS_PLATFORM_NEGATIVE [1-9][0-9]* output=0' out/compiler.stderr
for target in device sim; do
  for tool in CLANG SWIFT LLD; do
    grep -Fq "$tool"'_STATUS '"$target 0" out/compiler.stderr
  done
  grep -Fq "ARM64_LINK_PASS $target" out/compiler.stderr
done
echo REENTRANT_MACHO_TARGET_PASS
trap - EXIT
for target in sim device; do
  root=$(find "$dir" -type d -name "$target" | head -1)
  base="$root/Payload/Orchard.app"
  exe="$base/Orchard"
  xcrun vtool -show-build "$exe" | tee "out/$target/platform.txt"
  otool -L "$exe" | tee "out/$target/imports.txt"
  nm -gU "$exe" | tee "out/$target/symbols.txt"
  if [[ "$target" == device ]]; then
    codesign -fs - "$base"
    codesign --verify --deep --strict --verbose=2 "$base"
    (cd "$root" && zip -qry - Payload) > out/Orchard-resign.ipa
    unzip -tq out/Orchard-resign.ipa
  else
    codesign -fs - "$base"
    codesign --verify --deep --strict "$base"
    xcrun simctl install "$id" "$base"
    xcrun simctl launch --stderr="$PWD/out/child.log" "$id" org.localtest.orchidchild || true
    sleep 4
    cat out/child.log
    xcrun simctl io "$id" screenshot out/child.png
    grep -q "ORCHID_CHILD_READY score=42" out/child.log
  fi
done
echo NATIVE_CHILD_PASS
bash native/pulse-sim.sh "$id" "$dir"
