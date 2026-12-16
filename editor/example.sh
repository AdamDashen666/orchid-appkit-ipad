#!/bin/bash
set -euo pipefail
ruby editor/example.rb
proj=work/TrailStats/TrailStats.xcodeproj
xcodebuild -list -project "$proj"
xcodebuild -project "$proj" -scheme TrailStats -destination 'platform=macOS,arch=arm64' -configuration Release -derivedDataPath work/ExampleDerived CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO CODE_SIGN_IDENTITY="" build > out/example-build.log 2>&1 || { tail -60 out/example-build.log; exit 1; }
work/ExampleDerived/Build/Products/Release/TrailStats | tee out/native-output.txt
grep -qx 'Total: 42 km' out/native-output.txt
# Ship only our own project file and sources. Exclude Xcode user state.
mkdir -p work/Template/TrailStats.xcodeproj
cp -R editor/Example/. work/Template/
cp "$proj/project.pbxproj" work/Template/TrailStats.xcodeproj/
cp -R "$proj/xcshareddata" work/Template/TrailStats.xcodeproj/
(cd work && zip -qry ../out/TrailStats-project.zip Template)
