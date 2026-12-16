#!/bin/bash
set -euo pipefail
mkdir -p out work
xcodebuild -version | tee out/host-version.txt
test "$(uname -m)" = arm64
xcrun ibtool --errors --warnings --notices --compile work/MainMenu.nib nib/MainMenu.xib
file work/MainMenu.nib
if [ -d work/MainMenu.nib ]; then
    find work/MainMenu.nib -type f -exec file {} \;
fi
cp -R work/MainMenu.nib out/
echo 'LOCAL_MENU_COMPILED'
