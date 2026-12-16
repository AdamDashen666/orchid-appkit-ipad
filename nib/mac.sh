#!/bin/bash
set -eu -o pipefail
root=work/StudioMenu.app/Contents
kit=$root/Frameworks/StudioKit.framework
mkdir -p "$root/MacOS" "$root/Resources" "$kit"
cp work/MainMenu.nib "$root/Resources"
flags=(-target arm64-apple-macos14.0 -fobjc-arc -framework AppKit -framework Foundation -Wl,-headerpad_max_install_names)
xcrun --sdk macosx clang "${flags[@]}" launch/Main.m -o "$root/MacOS/MacProbe"
xcrun --sdk macosx clang "${flags[@]}" -dynamiclib -install_name @rpath/StudioKit.framework/StudioKit nib/MenuKit.m -o "$kit/StudioKit"
python3 - "$root" <<'PY'
import plistlib,sys
from pathlib import Path
root=Path(sys.argv[1])
(root/"Info.plist").write_bytes(plistlib.dumps(dict(CFBundleName="StudioMenu",CFBundleExecutable="MacProbe",
    CFBundleIdentifier="org.localtest.macprobe.macmenu",CFBundleVersion="1",CFBundleShortVersionString="1.0",
    NSMainNibFile="MainMenu",NSPrincipalClass="LocalStudioApplication",CFBundlePackageType="APPL")))
PY
python3 - "$root" <<'PY'
from pathlib import Path
import subprocess,sys
exe=Path(sys.argv[1])/"MacOS/MacProbe"
with open('out/mac-menu.log','wb') as f:
    try:r=subprocess.run([str(exe.resolve())],stdout=f,stderr=subprocess.STDOUT,timeout=20)
    except subprocess.TimeoutExpired:r=None
s=Path('out/mac-menu.log').read_text(errors='replace')
print(s)
assert r is not None and r.returncode==0 and 'MENU_CALLBACKS_PASS' in s and 'MENU_OUTLETS_PASS' in s
print('MENU_MAC_APPKIT_PASS')
PY
