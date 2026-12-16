"""Read-only inventory. Never copies Xcode, its frameworks or SDKs."""
import subprocess as sp, os, json, re, time, plistlib
from pathlib import Path
from collections import Counter
def read(*args):
    return sp.check_output(args,text=True,stderr=sp.STDOUT).strip()
root=Path(read("xcode-select","-p")).parent
sdk=Path(read("xcrun","--sdk","iphoneos","--show-sdk-path"))
info=plistlib.loads((root/"Info.plist").read_bytes())
main=root/"MacOS"/info["CFBundleExecutable"]
print(root,info.get("CFBundleShortVersionString"),read("lipo","-archs",main))
out=Path("out")
def deps(p):
    lines=read("otool","-arch","arm64","-L",p).splitlines()
    return [s.strip().split(" (compatibility")[0] for s in lines if s.startswith("\t")]
def kind(path):
    if path.startswith("@"):return "bundle_or_rpath"
    path=re.sub(r"\.framework/Versions/[^/]+/",".framework/",path)
    tbd=sdk/(path.lstrip("/").removesuffix(".dylib")+".tbd")
    if tbd.exists():return "sdk_path_found"
    return "no_sdk_path"
items={"main":deps(main)}
errors={}
for folder in ["Frameworks","SharedFrameworks","PrivateFrameworks","OtherFrameworks"]:
    for fw in sorted((root/folder).glob("*.framework")):
        binary=fw/fw.stem
        if not binary.is_file(): continue
        key=str(fw.relative_to(root))
        try:items[key]=deps(binary)
        except sp.CalledProcessError as e:errors[key]=e.output[:180]
summary={k:info.get(k) for k in ["CFBundleShortVersionString","NSPrincipalClass","NSMainNibFile","LSMinimumSystemVersion"]}
summary["direct"]={p:kind(p) for p in items["main"]}
summary["images"]=len(items)
summary["scan_errors"]=errors
allpaths=sorted(set(p for v in items.values() for p in v))
summary["all_unique"]=dict(Counter(map(kind,allpaths)))
summary["absent_paths"]=[p for p in allpaths if kind(p)=="no_sdk_path"]
summary["swift_paths"]=[p for p in allpaths if "swift" in p.lower()]
summary["services"]={}
for folder in ["XPCServices","PlugIns","Developer/usr/bin","Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin"]:
    d=root/folder
    if d.exists(): summary["services"][folder]=sorted(x.name for x in d.iterdir())
print(json.dumps(summary["direct"],indent=2),summary["images"],summary["all_unique"])
(out/"dependencies.json").write_text(json.dumps(items,indent=2))
(out/"summary.json").write_text(json.dumps(summary,indent=2))
try:
    print("macOS host launch only")
    r=sp.run(["open","-g",root.parent],capture_output=True,text=True,timeout=30)
    print("open",r.returncode,r.stderr)
    time.sleep(8)
    print("host process",sp.run(["pgrep","-x","Xcode"],capture_output=True,text=True).stdout or "not found")
except Exception as e:print(e)
