import sys,plistlib
from pathlib import Path
app=Path(sys.argv[1])
p=plistlib.loads(Path("reference/shim/Info-ios.plist").read_bytes())
p.update(CFBundleIdentifier="org.localtest.macprobe",CFBundleSupportedPlatforms=["iPhoneOS" if sys.argv[2]=="iphoneos" else "iPhoneSimulator"],UIDeviceFamily=[2],SHIMControllerReplay=False,UIFileSharingEnabled=True,LSSupportsOpeningDocumentsInPlace=True)
(app/"Info.plist").write_bytes(plistlib.dumps(p))
f={k:p[k] for k in ("CFBundleVersion","CFBundleShortVersionString","MinimumOSVersion","CFBundleSupportedPlatforms")}
f.update(CFBundleIdentifier=p["CFBundleIdentifier"]+".appkitshim",CFBundlePackageType="FMWK",CFBundleExecutable="AppKitShim",CFBundleName="AppKitShim")
(app/"Frameworks/AppKitShim.framework/Info.plist").write_bytes(plistlib.dumps(f))
