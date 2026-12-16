"""Measure necessary conditions at the SDK and dynamic library boundary."""
from audit import main,root,items,out,read,summary
import subprocess as sp, re,json
exports=set((out/"iphoneos-exports.txt").read_text().split())
p=read("otool","-arch","arm64","-l",main)
direct={}
for cmd in p.split("Load command "):
    m=re.search(r"cmd (LC_\w+)\s+cmdsize \d+\s+name (.*?) \(offset",cmd)
    if m: direct[m[2]]=m[1]
tests={}
for name in items:
    if name=="main":binary=main
    else:
        fw=root/name
        if fw.stem not in ["IDEKit","IDEFoundation","DVTKit","DVTFoundation","SourceEditor","IDESourceEditor"]:continue
        binary=fw/fw.stem
    text=read("nm","-arch","arm64","-um",binary)
    appkit=set(re.findall(r"(\S+) \(from AppKit\)",text))
    sm=set(re.findall(r"(\S+) \(from ServiceManagement\)",text))
    tests[name]=dict(appkit=len(appkit),not_exported_by_shim=len(appkit-exports),
                     sample=sorted(x for x in appkit-exports if x.startswith("_OBJC_CLASS_"))[:18],
                     service_management=sorted(sm),swift_symbol_count=len(re.findall(r" _\$s",text)))
services=sorted(str(p.relative_to(root)) for folder in ["SharedFrameworks","Frameworks","PlugIns","OtherFrameworks"] for p in (root/folder).rglob("*.xpc") if p.is_dir())
data=dict(load_commands=direct,imports=tests,nested_xpc=services)
print(json.dumps(data,indent=2))
(out/"detail.json").write_text(json.dumps(data,indent=2))
assert "AppKit" in str(direct) and len(tests)>1
