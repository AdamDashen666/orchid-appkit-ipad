"""Build metadata for a minimal UI test. Generate only the example's own symbol declarations."""
from pathlib import Path
import sys,plistlib,shutil,os
import json
app=Path(sys.argv[1])
app.mkdir(parents=True,exist_ok=True)
sim=sys.argv[2]=="iphonesimulator"
def info(name,bid,display,is_sim):
    return dict(CFBundleName=name,CFBundleExecutable=name,CFBundleDisplayName=display,CFBundleIdentifier="org.localtest."+bid,
                CFBundleVersion="1",CFBundleShortVersionString="0.1",CFBundlePackageType="APPL",CFBundleDevelopmentRegion="en",
                UIDeviceFamily=[2],LSRequiresIPhoneOS=True,MinimumOSVersion="17.0",UILaunchScreen={},
                UIFileSharingEnabled=True,LSSupportsOpeningDocumentsInPlace=True,
                UISupportedInterfaceOrientations=["UIInterfaceOrientation"+v for v in ["Portrait","PortraitUpsideDown","LandscapeLeft","LandscapeRight"]],
                CFBundleSupportedPlatforms=["iPhoneSimulator" if is_sim else "iPhoneOS"])
def write(name,data):
    (app/name).write_bytes(plistlib.dumps(data,fmt=plistlib.FMT_XML))
if "--editor" not in sys.argv:
    write("Info.plist",info("OrchidNative","orchidnative","Orchid Native",sim))
shutil.copytree("native/Examples",app/"Examples",dirs_exist_ok=True)
if "--standard" in sys.argv:
    shutil.copyfile("native/ScoreStandard.swift",app/"Examples/Score.swift")
    shutil.copyfile("native/WindowInteractive.m",app/"Examples/Window.m")
    if "--editor" in sys.argv:
        pulse=app/"Pulse"
        shutil.copytree("native/Pulse",pulse/"Sources",dirs_exist_ok=True)
        proj=Path("work/Pulse/Pulse.xcodeproj")
        dest=pulse/"Pulse.xcodeproj"
        dest.mkdir(exist_ok=True)
        shutil.copyfile(proj/"project.pbxproj",dest/"project.pbxproj")
        shutil.copytree(proj/"xcshareddata",dest/"xcshareddata",dirs_exist_ok=True)
        shutil.copyfile(proj.parent/"Sources/Excluded.swift",pulse/"Sources/Excluded.swift")
    else:
        shutil.copytree("native/Pulse",app/"Pulse",dirs_exist_ok=True)
    if "--editor" in sys.argv:
        proj=Path("work/Orchard/Orchard.xcodeproj")
        dest=app/"Examples/Orchard.xcodeproj"
        dest.mkdir(exist_ok=True)
        shutil.copyfile(proj/"project.pbxproj",dest/"project.pbxproj")
        shutil.copytree(proj/"xcshareddata",dest/"xcshareddata",dirs_exist_ok=True)
        shutil.copyfile(proj.parent/"Excluded.swift",app/"Examples/Excluded.swift")
    for name in json.loads(Path("native/stdlib-lock.json").read_bytes()):
        if name.startswith("embedded/") or (not sim and name.startswith("iphonesimulator/")):continue
        dest=app/"Modules"/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(Path("work/oss-swift")/name,dest)
shutil.copytree("native/Notices",app/"Notices",dirs_exist_ok=True)
if os.environ.get("ORCHID_SOURCE_ENGINE"):
    checksum=os.environ["ORCHID_SOURCE_SHA256"]
    if len(checksum)!=64 or any(c not in "0123456789abcdef" for c in checksum):
        raise ValueError("review the input library digest")
    (app/"Notices/NATIVE-ORIGIN.md").write_text(
        Path("native/rebuild/ORIGIN.md").read_text(encoding="utf-8")+"\nSHA-256 before packaging: "+checksum+"\n",
        encoding="utf-8")
for name in ["CMARK","LLVM","SWIFT","SWIFTSYNTAX","COMPILERRT","LIBCXX"]:
    shutil.copy2("editor/compiler/vendor/"+name+"-LICENSE.txt",app/"Notices")
# Only our intentionally small, handwritten public API surface.
libs={
 "System":("/usr/lib/libSystem.B.dylib",["dyld_stub_binder","___stack_chk_fail","___stack_chk_guard","_memcpy","_memset","_bzero","_strlen","_memcmp","_memmove","_malloc","_free","_calloc","_realloc"]),
 "objc":("/usr/lib/libobjc.A.dylib",["_objc_alloc","_objc_alloc_init","_objc_msgSend","_objc_msgSendSuper2","_objc_autoreleasePoolPush","_objc_autoreleasePoolPop","__objc_empty_cache","__objc_empty_vtable","_objc_retain","_objc_release","_objc_storeStrong","_objc_retainAutoreleasedReturnValue","_objc_claimAutoreleasedReturnValue","_objc_autoreleaseReturnValue"]),
 "Foundation":("/System/Library/Frameworks/Foundation.framework/Foundation",["_NSLog","_OBJC_CLASS_$_NSString","_OBJC_CLASS_$_NSObject","_OBJC_METACLASS_$_NSObject"]),
 "CoreFoundation":("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation",["___CFConstantStringClassReference"]),
 "UIKit":("/System/Library/Frameworks/UIKit.framework/UIKit",["_UIApplicationMain","_OBJC_METACLASS_$_UIResponder","_OBJC_METACLASS_$_UIViewController"]+["_OBJC_CLASS_$_"+n for n in ("UIResponder","UIWindow","UIScreen","UILabel","UIViewController","UIView","UIFont","UIColor","UIButton")])
}
for target in (["device","sim"] if sim else ["device"]):
    folder=app/target
    folder.mkdir(exist_ok=True)
    (folder/"Child.plist").write_bytes(plistlib.dumps(info("Orchard","orchidchild","Orchard",target=="sim")))
    for name,(path,symbols) in libs.items():
        arch="arm64-ios-simulator" if target=="sim" else "arm64-ios"
        text=f"""--- !tapi-tbd
tbd-version: 4
targets: [ {arch} ]
install-name: '{path}'
exports:
  - targets: [ {arch} ]
    symbols: [ {', '.join(symbols)} ]
...
"""
        (folder/("lib"+name+".tbd")).write_text(text,encoding="ascii")
