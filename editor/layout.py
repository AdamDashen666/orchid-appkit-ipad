import sys,plistlib,os
from pathlib import Path
sdk=sys.argv[1]
common=dict(CFBundleName="Orchid",CFBundleExecutable="Orchid",CFBundleIdentifier="org.localtest.orchideditor",CFBundleDisplayName="Orchid",CFBundleVersion="22",CFBundleShortVersionString="0.14.2",CFBundlePackageType="APPL")
if os.environ.get('ORCHID_SOURCE_ENGINE'):
    common.update(CFBundleShortVersionString="0.14.3",CFBundleVersion="23")
if os.environ.get('ORCHID_STUDIO')=='1':
    if not os.environ.get('ORCHID_SOURCE_ENGINE'):raise ValueError('source compiler required')
    common.update(CFBundleShortVersionString="0.15.2",CFBundleVersion="26")
    if os.environ.get('ORCHID_0153')=='1':
        common.update(CFBundleShortVersionString="0.15.3",CFBundleVersion="27")
if sdk=="macosx":
    Path("work/Orchid.app/Contents/Info.plist").write_bytes(plistlib.dumps(dict(common,LSMinimumSystemVersion="14.0",NSHighResolutionCapable=True)))
    sys.exit()
root=Path("work")/sdk/"Payload/Orchid.app"
p=plistlib.loads(Path("reference/shim/Info-ios.plist").read_bytes())
p.update(common,CFBundleSupportedPlatforms=["iPhoneOS" if sdk=="iphoneos" else "iPhoneSimulator"],UIDeviceFamily=[2],SHIMControllerReplay=False,UIFileSharingEnabled=True,LSSupportsOpeningDocumentsInPlace=True,UIRequiresFullScreen=False,UISupportedInterfaceOrientations=["UIInterfaceOrientation"+v for v in ["Portrait","PortraitUpsideDown","LandscapeLeft","LandscapeRight"]])
icons=dict(CFBundlePrimaryIcon=dict(CFBundleIconFiles=["Orchid76","Orchid83.5","Orchid40"]))
p["CFBundleIcons~ipad"]=icons
p["CFBundleIcons"]=icons
if os.environ.get('ORCHID_STUDIO')=='1':p['MinimumOSVersion']='18.0'
(root/"Info.plist").write_bytes(plistlib.dumps(p))
f={k:p[k] for k in ("CFBundleVersion","CFBundleShortVersionString","MinimumOSVersion","CFBundleSupportedPlatforms")}
f.update(CFBundleIdentifier=p["CFBundleIdentifier"]+".appkitshim",CFBundlePackageType="FMWK",CFBundleExecutable="AppKitShim",CFBundleName="AppKitShim")
(root/"Frameworks/AppKitShim.framework/Info.plist").write_bytes(plistlib.dumps(f))
