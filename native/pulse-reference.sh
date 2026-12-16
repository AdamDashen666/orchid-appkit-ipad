#!/bin/bash
set -euo pipefail
ruby native/pulse.rb
(cd work && zip -qry ../out/Pulse-project.zip Pulse)
xcodebuild -project work/Pulse/Pulse.xcodeproj -scheme Pulse -configuration Release -destination 'generic/platform=iOS Simulator' -derivedDataPath work/PulseDerived ARCHS=arm64 ONLY_ACTIVE_ARCH=YES CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO build >out/pulse-reference-build.log 2>&1 || { tail -45 out/pulse-reference-build.log; exit 1; }
ref=work/PulseDerived/Build/Products/Release-iphonesimulator/Pulse.app
codesign -fs - "$ref"
codesign --verify --deep --strict "$ref"
echo PULSE_XCODE_BUILD_PASS
