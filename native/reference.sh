#!/bin/bash
set -euo pipefail
ruby native/project.rb
(cd work && zip -qry ../out/Orchard-project.zip Orchard)
xcodebuild -project work/Orchard/Orchard.xcodeproj -scheme Orchard -configuration Release -destination 'generic/platform=iOS Simulator' -derivedDataPath work/OrchardDerived ARCHS=arm64 ONLY_ACTIVE_ARCH=YES CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO build >out/orchard-reference.log 2>&1 || { tail -55 out/orchard-reference.log; exit 1; }
ref=work/OrchardDerived/Build/Products/Release-iphonesimulator/Orchard.app
codesign -fs - "$ref"
codesign --verify --deep --strict "$ref"
shasum -a 256 work/Orchard/Score.swift work/Orchard/Window.m work/Orchard/Orchard.xcodeproj/project.pbxproj | tee out/project-sources.txt
