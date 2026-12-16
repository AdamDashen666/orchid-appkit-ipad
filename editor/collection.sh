#!/bin/bash
set -euo pipefail
mkdir -p work out
if [[ ! -f work/TrailStats/TrailStats.xcodeproj/project.pbxproj ]]; then ruby editor/example.rb; fi
if [[ ! -f work/Orchard/Orchard.xcodeproj/project.pbxproj ]]; then ruby native/project.rb; fi
root=work/Expedition
w=$root/Expedition.xcworkspace
mkdir -p "$w"
cp editor/Expedition.xml "$w/contents.xcworkspacedata"
# Copy only known files generated from this repository, never Xcode's personal workspace state.
mkdir -p "$root/Trails/TrailStats.xcodeproj" "$root/Orchard/Orchard.xcodeproj"
cp -R editor/Example/. "$root/Trails/"
cp work/Orchard/{Score.swift,Window.m,Excluded.swift} "$root/Orchard/"
for name in TrailStats Orchard; do
  path=work/$name/$name.xcodeproj
  dest=$root/$name/$name.xcodeproj
  if [[ "$name" == TrailStats ]]; then dest=$root/Trails/TrailStats.xcodeproj; fi
  cp "$path/project.pbxproj" "$dest/"
  cp -R "$path/xcshareddata" "$dest/"
done
(cd work && zip -qry ../out/Expedition-workspace.zip Expedition)
xcrun --sdk macosx clang -target arm64-apple-macos14.0 -fobjc-arc -Werror=implicit-function-declaration \
    editor/TestCollection.m editor/Collection.m editor/Project.m editor/Workspace.m -framework Foundation -o work/TestCollection
work/TestCollection
xcrun --sdk macosx clang -target arm64-apple-macos14.0 -fobjc-arc -Werror=implicit-function-declaration \
    editor/TestImport.m editor/Import.m editor/Collection.m editor/Project.m editor/Workspace.m -framework Foundation -o work/TestImport
work/TestImport
# Test Xcode on an isolated copy so it cannot modify the template included in the app.
cp -R "$root" work/Compare
w=work/Compare/Expedition.xcworkspace
xcodebuild -list -workspace "$w" -json > out/schemes.json
python3 - <<'PY'
from pathlib import Path
import json
d=json.loads(Path('out/schemes.json').read_text())
print('XCODE_SCHEMES',d)
assert {'Orchard','TrailStats'}<=set(d['workspace']['schemes'])
PY
for scheme in TrailStats Orchard; do
  dest='platform=macOS,arch=arm64'
  if [[ "$scheme" == Orchard ]]; then dest='generic/platform=iOS Simulator'; fi
  xcodebuild -workspace "$w" -scheme "$scheme" -configuration Release -destination "$dest" -derivedDataPath work/CompareBuild \
      ARCHS=arm64 ONLY_ACTIVE_ARCH=YES CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO build \
      > "out/workspace-$scheme.log" 2>&1 || { tail -50 "out/workspace-$scheme.log"; exit 1; }
  grep -F '** BUILD SUCCEEDED **' "out/workspace-$scheme.log"
done
work/CompareBuild/Build/Products/Release/TrailStats | tee out/workspace-output.txt
grep -Fxq 'Total: 42 km' out/workspace-output.txt
test -s work/CompareBuild/Build/Products/Release-iphonesimulator/Orchard.app/Orchard
echo XCODE_WORKSPACE_PASS
