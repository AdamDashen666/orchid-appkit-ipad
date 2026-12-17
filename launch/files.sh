#!/bin/bash
set -euo pipefail
mkdir -p work out
xcodebuild -version | tee out/host.txt
python3 editor/host.py work/Host.m
cat editor/OpenPanel.m >> work/Host.m
xcrun --sdk macosx clang -target arm64-apple-macos14.0 -fobjc-arc -Wl,-headerpad_max_install_names \
    launch/Files.m editor/Selection.m editor/Import.m -framework Foundation -framework AppKit -o work/MacProbe-mac
cp work/MacProbe-mac out/Files-mac
nm -um out/Files-mac > out/mac-imports.txt
python3 - <<'PY'
import subprocess
with open('out/configuration.log','wb') as log:
    subprocess.run(['work/MacProbe-mac','--mac-panel-check'],timeout=45,stdout=log,stderr=log,check=True)
PY
grep -F FILES_MAC_CONFIGURATION_PASS out/configuration.log
for sdk in iphoneos iphonesimulator; do
    base=work/$sdk
    app=$base/Payload/MacProbe.app
    fw=$app/Frameworks/AppKitShim.framework
    mkdir -p "$fw"
    platform=ios
    target=arm64-apple-ios17.0
    if [[ "$sdk" = iphonesimulator ]]; then target+=-simulator; platform=iossimulator; fi
    xcrun --sdk "$sdk" clang -target "$target" -fobjc-arc -dynamiclib -install_name @rpath/AppKitShim.framework/AppKitShim \
         -framework UIKit -framework QuartzCore -framework CoreGraphics -framework Metal -framework GameController \
         -framework UniformTypeIdentifiers -framework Foundation work/Host.m -o "$fw/AppKitShim"
    python3 scripts/layout.py "$app" "$sdk"
    plutil -replace CFBundleIdentifier -string org.localtest.macprobe.files "$app/Info.plist"
    plutil -replace CFBundleDisplayName -string 'Studio Files' "$app/Info.plist"
    plutil -replace CFBundleIdentifier -string org.localtest.macprobe.files.appkitshim "$fw/Info.plist"
    python3 scripts/retag.py work/MacProbe-mac "$app/MacProbe" "$platform" "$(xcrun --sdk "$sdk" --show-sdk-version)"
    python3 scripts/paths.py "$app/MacProbe"
    chmod +x "$app/MacProbe"
    otool -L "$app/MacProbe" > "out/$sdk-load.txt"
    nm -um "$app/MacProbe" > "out/$sdk-imports.txt"
    nm -gUj "$fw/AppKitShim" > "out/$sdk-exports.txt"
    python3 editor/symbols.py "$sdk"
    codesign -fs - "$fw"
    codesign -fs - "$app"
    codesign --verify --deep --strict "$app"
done
(cd work/iphoneos && zip -qry ../../out/StudioFiles-resign.ipa Payload)
python3 scripts/check_ipa.py out/StudioFiles-resign.ipa
cp work/iphonesimulator/Payload/MacProbe.app/MacProbe out/Files-sim
python3 - <<'PY'
import sys,json
sys.path.insert(0,'host')
from pathlib import Path
from install import create
udid,info=create()
Path('work/device.txt').write_text(udid)
Path('out/selected.json').write_text(json.dumps(info,indent=2))
PY
id=$(cat work/device.txt)
trap 'xcrun simctl shutdown "$id" || true; xcrun simctl delete "$id" || true' EXIT
xcrun simctl bootstatus "$id" -b
# The independent UIKit source app owns both documents. It can also
# present the regular system export panel on newer runtimes.
provider=work/fixture/StudioSource.app
mkdir -p "$provider/Examples/Field Notes"
printf 'print(6 * 7)\n' > "$provider/Examples/Distance.swift"
printf 'print(6 * 7)\n' > "$provider/Examples/Field Notes/main.swift"
python3 - "$provider" <<'PY'
import sys,plistlib
from pathlib import Path
scenes={'UIWindowSceneSessionRoleApplication':[dict(UISceneConfigurationName='Main',UISceneDelegateClassName='OriginScene')]}
meta=dict(CFBundleDisplayName='Studio Source',CFBundleName='Studio Source',CFBundleExecutable='StudioSource',
          CFBundleIdentifier='org.localtest.macprobe.origin',CFBundlePackageType='APPL',CFBundleVersion='1',CFBundleShortVersionString='1.0',
          MinimumOSVersion='17.0',CFBundleSupportedPlatforms=['iPhoneSimulator'],UIDeviceFamily=[2],LSRequiresIPhoneOS=True,
          UIFileSharingEnabled=True,LSSupportsOpeningDocumentsInPlace=True,UILaunchScreen={},
          UIApplicationSceneManifest=dict(UIApplicationSupportsMultipleScenes=False,UISceneConfigurations=scenes))
(Path(sys.argv[1])/'Info.plist').write_bytes(plistlib.dumps(meta))
PY
xcrun --sdk iphonesimulator clang -target arm64-apple-ios17.0-simulator -O2 -fobjc-arc \
    -framework UIKit -framework Foundation editor/handoff/Source.m -o "$provider/StudioSource"
codesign -fs - "$provider"
codesign --verify --deep --strict "$provider"
python3 - "$id" "$provider" <<'PY'
import sys
sys.path.insert(0,'host')
from install_test import install_own
for folder in (sys.argv[2],'work/iphonesimulator/Payload/MacProbe.app'):
    install_own(sys.argv[1],folder)
PY
sed 's|../editor/EditorUI.swift|../launch/FilesUI.swift|' editor/project.rb > work/Files.rb
ruby work/Files.rb
status=0
xcodebuild test -project work/EditorChecks.xcodeproj -scheme EditorChecks -destination "platform=iOS Simulator,id=$id" \
    -derivedDataPath work/Derived -parallel-testing-enabled NO -only-testing:OrchidUITests/FilesUI \
    -resultBundlePath work/Files.xcresult > out/ui.log 2>&1 || status=$?
tail -36 out/ui.log
xcrun simctl spawn "$id" log show --style compact --last 10m --predicate 'process == "MacProbe" AND (eventMessage BEGINSWITH "ORCHID_" OR eventMessage BEGINSWITH "FILES_")' > out/files-events.log || true
cat out/files-events.log
if [[ "$status" != 0 ]]; then
    # File Provider may render a content error even though it published
    # both local containers. Retain status codes, omitting paths and PII.
    xcrun simctl spawn "$id" log show --style compact --last 8m --predicate '(process == "fileproviderd" OR process == "com.apple.DocumentManagerUICore.Service" OR process == "FileProvider") AND (eventMessage CONTAINS[c] "error" OR eventMessage CONTAINS[c] "failed")' | python3 -c 'import sys,re,collections; print(collections.Counter(re.findall(r"[A-Za-z0-9_.]+(?:Domain|Error) (?:Code=)?-?[0-9]+",sys.stdin.read())).most_common(25))' > out/provider-errors.txt || true
    # Only status markers for this disposable simulation, no file contents.
    xcrun simctl spawn "$id" log show --style compact --last 10m --predicate 'process == "MacProbe" AND (eventMessage CONTAINS "Picker" OR eventMessage CONTAINS "Presentation")' | tail -25 > out/ui-events.log || true
fi
xcrun xcresulttool export attachments --path work/Files.xcresult --output-path work/attachments || true
xcrun simctl get_app_container "$id" org.localtest.macprobe.files data > work/container.txt
xcrun simctl get_app_container "$id" org.localtest.macprobe.origin data > work/provider.txt
python3 - <<'PY'
import json,shutil,hashlib
from pathlib import Path
d=Path('work/attachments')
if (d/'manifest.json').is_file():
    for case in json.loads((d/'manifest.json').read_bytes()):
        for item in case.get('attachments',[]):
            for key in ['export-start','export-local','export-done','export-failed','file','folder-open','folder','select','preserve','result','failure','pending','project','source','local','copied','open','unchanged-source','unchanged-examples','context','branch-source','branch-examples','row-source','row-examples','list','modes','unavailable','retried']:
                name='Files-'+key
                if name in item.get('suggestedHumanReadableName',''):
                    shutil.copyfile(d/item['exportedFileName'],'out/'+name+'.png')
                    break
p=Path(Path('work/container.txt').read_text().strip())/'Documents'
udid=Path('work/device.txt').read_text()
q=Path(Path('work/provider.txt').read_text().strip())/'Documents'
assert all(x.is_absolute() and udid.lower() in str(x).lower() for x in (p,q)) and p!=q
assert not (p/'Examples').exists() and not (q/'Import-01').exists()
seen={}
for leaf in ['Examples/Distance.swift','Examples/Field Notes/main.swift','Import-01/Distance.swift','Import-02/main.swift']:
    file=(q if leaf.startswith('Examples/') else p)/leaf
    if not file.is_file():continue
    assert file.read_bytes()==b'print(6 * 7)\n'
    seen[leaf]=hashlib.sha256(file.read_bytes()).hexdigest()
Path('out/observed.json').write_text(json.dumps(seen,indent=2))
print('FILES_ISOLATED_CONTAINERS',list(seen))
PY
test "$status" == 0
grep -q FILES_CROSS_APP_FIXTURE out/ui.log
grep -q FILES_COPY_AND_CANCEL_PASS out/ui.log
grep -q FILES_FOLDER_COPY_PASS out/ui.log
python3 - <<'PY'
import json
if int(json.load(open('out/selected.json'))['platform'].split('.')[0]) >= 27:
    assert 'FILES_EXPORT_COPIES Saved 2' in open('out/ui.log').read()
PY
python3 -c "import json; assert {'Import-01/Distance.swift','Import-02/main.swift'} <= set(json.load(open('out/observed.json')))"
echo STUDIO_FILES_PASS
