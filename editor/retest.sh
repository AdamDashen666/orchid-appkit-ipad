#!/bin/bash
# Simulate only a clean test user. All executable files come from this same workflow.
set -euo pipefail
mkdir -p work out
if [[ "$1" = prepare ]]; then
    (
        shasum -a 256 work/iphonesimulator/Payload/Orchid.app/Orchid \
          work/iphonesimulator/Payload/Orchid.app/Frameworks/AppKitShim.framework/AppKitShim \
          work/iphonesimulator/Payload/Orchid.app/Frameworks/OrcCC.framework/OrcCC \
          work/OrchardDerived/Build/Products/Release-iphonesimulator/Orchard.app/Orchard \
          work/PulseDerived/Build/Products/Release-iphonesimulator/Pulse.app/Pulse
        planner=work/iphonesimulator/Payload/Orchid.app/Frameworks/OrchidPlan.framework/OrchidPlan
        if [[ -f "$planner" ]]; then shasum -a 256 "$planner"; fi
    ) > out/simulator-sha256.txt
    COPYFILE_DISABLE=1 tar -cf simulator-only.tar work/iphonesimulator/Payload/Orchid.app \
      work/OrchardDerived/Build/Products/Release-iphonesimulator/Orchard.app \
      work/PulseDerived/Build/Products/Release-iphonesimulator/Pulse.app \
      out/native-output.txt out/simulator-sha256.txt
    exit 0
fi
test "$1" = run
tar -xf simulator-only.tar
test "$(uname -m)" = arm64
if [[ "$ORCHID_RUNTIME" == 27.* ]]; then
    export DEVELOPER_DIR="$(python3 - <<'PY'
from pathlib import Path
import plistlib,re
def version(p):return tuple(int(s) for s in re.findall(r'\d+',plistlib.loads((p/'Contents/Info.plist').read_bytes())['CFBundleShortVersionString']))
print(max((x.resolve() for x in Path('/Applications').glob('Xcode*.app') if (x/'Contents/Developer').is_dir()),key=version)/'Contents/Developer')
PY
)"
fi
(sw_vers; xcodebuild -version; node --version; xcrun simctl list runtimes) | tee out/retest-environment.txt
shasum -a 256 -c out/simulator-sha256.txt | tee out/identity.log
codesign --verify --deep --strict work/iphonesimulator/Payload/Orchid.app
bash editor/sim.sh 2>&1 | tee out/simulator.log
python3 editor/retest.py out
