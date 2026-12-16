import sys,plistlib
from pathlib import Path
sdk=sys.argv[1]
common=dict(CFBundleName="Orchid",CFBundleExecutable="Orchid",CFBundleIdentifier="org.localtest.orchideditor",CFBundleDisplayName="Orchid",CFBundleVersion="13",CFBundleShortVersionString="0.11.1",CFBundlePackageType="APPL")
if sdk=="macosx":
    Path("work/Orchid.app/Contents/Info.plist").write_bytes(plistlib.dumps(dict(common,LSMinimumSystemVersion="14.0",NSHighResolutionCapable=True)))
    sys.exit()
root=Path("work")/sdk/"Payload/Orchid.app"
p=plistlib.loads(Path("reference/shim/Info-ios.plist").read_bytes())
p.update(common,CFBundleSupportedPlatforms=["iPhoneOS" if sdk=="iphoneos" else "iPhoneSimulator"],UIDeviceFamily=[2],SHIMControllerReplay=False,UIFileSharingEnabled=True,LSSupportsOpeningDocumentsInPlace=True,UIRequiresFullScreen=False,UISupportedInterfaceOrientations=["UIInterfaceOrientation"+v for v in ["Portrait","PortraitUpsideDown","LandscapeLeft","LandscapeRight"]])
icons=dict(CFBundlePrimaryIcon=dict(CFBundleIconFiles=["Orchid76","Orchid83.5","Orchid40"]))
p["CFBundleIcons~ipad"]=icons
p["CFBundleIcons"]=icons
(root/"Info.plist").write_bytes(plistlib.dumps(p))
f={k:p[k] for k in ("CFBundleVersion","CFBundleShortVersionString","MinimumOSVersion","CFBundleSupportedPlatforms")}
f.update(CFBundleIdentifier=p["CFBundleIdentifier"]+".appkitshim",CFBundlePackageType="FMWK",CFBundleExecutable="AppKitShim",CFBundleName="AppKitShim")
(root/"Frameworks/AppKitShim.framework/Info.plist").write_bytes(plistlib.dumps(f))
