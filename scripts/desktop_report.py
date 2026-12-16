"""Read-only Xcode compatibility inventory. Never copies or runs an Apple binary on another OS."""
from pathlib import Path
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
import json, os, plistlib, re, subprocess, time, sys

OUT=Path("out")
OUT.mkdir(exist_ok=True)
DYLIB={"LC_LOAD_DYLIB","LC_LOAD_UPWARD_DYLIB","LC_REEXPORT_DYLIB","LC_LOAD_WEAK_DYLIB","LC_LAZY_LOAD_DYLIB"}
OPTIONAL={"LC_LOAD_WEAK_DYLIB","LC_LAZY_LOAD_DYLIB"}
KEYS=("CFBundleShortVersionString","CFBundleVersion","LSMinimumSystemVersion","NSPrincipalClass","NSMainNibFile")

def run(*args,env=None,timeout=40):
    return subprocess.run(args,text=True,errors='replace',capture_output=True,timeout=timeout,env=env)

def scan_commands(text):
    dependencies=[]
    rpaths=[]
    for entry in text.split('Load command ')[1:]:
        match=re.search(r'\bcmd (LC_[A-Z0-9_]+)\s+cmdsize \d+\s+(name|path) (.+?) \(offset',entry)
        if not match:continue
        command,path=match[1],match[3]
        if command in DYLIB:dependencies.append((command,path))
        elif command=="LC_RPATH":rpaths.append(path)
    return dependencies,rpaths

def normalize(path):
    return re.sub(r"\.framework/Versions/[^/]+/",".framework/",path)

def sdk_path(path,sdk):
    if path.startswith("@"):return False
    canonical=normalize(path).removeprefix('/').removesuffix(".dylib")
    return (sdk/(canonical+".tbd")).is_file()

def load_items(root,sdk,shim,env):
    files={"main":root/"MacOS/Xcode"}
    for dirname in ("Frameworks","SharedFrameworks","PrivateFrameworks","OtherFrameworks","SystemFrameworks","InternalFrameworks","PlugIns"):
        for bundle in sorted((root/dirname).glob("*")):
            if bundle.suffix not in (".framework",".ideplugin",".plugin",".bundle"):continue
            name=bundle.stem
            path=bundle/name
            if not path.is_file():
                pl=bundle/"Contents/Info.plist"
                if not pl.is_file():continue
                name=plistlib.loads(pl.read_bytes()).get("CFBundleExecutable",name)
                path=bundle/"Contents/MacOS"/name
            if path.is_file():files[str(bundle.relative_to(root))]=path
    def inspect(pair):
        key,path=pair
        arches=run("xcrun","lipo","-archs",path,env=env).stdout.split()
        arch="arm64" if "arm64" in arches or "arm64e" not in arches else "arm64e"
        result=run("xcrun","otool","-arch",arch,"-l",path,env=env)
        if result.returncode:return key,dict(error=result.stderr[:600],archs=arches)
        links,search=scan_commands(result.stdout)
        symbols=run("xcrun","nm","-arch",arch,"-um",path,env=env)
        exports=run("xcrun","nm","-arch",arch,"-gUj",path,env=env).stdout
        principal="_OBJC_CLASS_$_IDEApplication" in exports.splitlines()
        imports=set(re.findall(r"(\S+) \(from AppKit\)",symbols.stdout))
        sm=set(re.findall(r"(\S+) \(from ServiceManagement\)",symbols.stdout))
        swift=sum(' _$s' in line for line in symbols.stdout.splitlines())
        return key,dict(arch=arch,principalExport=principal,loads=links,rpaths=search,swiftImports=swift,appkit=sorted(imports),
                        missing=sorted(imports-shim),serviceManagement=sorted(sm),
                        nmError=symbols.stderr[:450] if symbols.returncode else "",archs=arches)
    with ThreadPoolExecutor(max_workers=4) as pool:items=dict(pool.map(inspect,files.items()))
    return items,files

def dependency_report(items,files,sdk):
    # Resolve against images in this scan. A unique framework basename is only a
    # candidate, not proof that dyld can resolve that image at launch.
    byname={}
    for key,path in files.items():byname.setdefault(path.name,[]).append(key)
    for name,item in items.items():
        if 'error' in item:continue
        hard,weak,absent=[],[],[]
        for cmd,path in item["loads"]:
            if cmd in OPTIONAL:
                weak.append(path); continue
            candidates=byname.get(Path(path).name,[])
            if len(candidates)==1 and (path.startswith('@') or '/Xcode.app/Contents/' in path):
                hard.append(candidates[0])
            elif not sdk_path(path,sdk):absent.append(path)
        item.update(requiredCandidate=sorted(set(hard)),optional=sorted(set(weak)),outsideSDK=sorted(set(absent)))
    analyses={}
    for base in ("main","IDEKit","IDEFoundation","SourceEditor","DVTKit","IDESourceEditor","DVTFoundation"):
        choices=["main"] if base=="main" else byname.get(base,[])
        if len(choices)!=1:continue
        q=deque(choices); visited=set()
        while q:
            key=q.popleft()
            if key in visited:continue
            visited.add(key)
            q.extend(items[key].get('requiredCandidate',[]))
        def combine(what):return sorted({x for k in visited for x in items[k].get(what,[])})
        analyses[base]=dict(seed=choices[0],candidateCount=len(visited),members=sorted(visited),
                          numAppKit=len(combine('appkit')),numMissing=len(combine('missing')),
                          missingAppKit=combine('missing'),outsideSDK=combine('outsideSDK'),
                          unresolved=[k for k in sorted(visited) if 'error' in items[k]])
    return analyses

def host_control(app):
    # Dedicated Actions VM only. Observe frameworks mapped by an unmodified macOS
    # launch. Do not interpret an existing process as proof of a working editor.
    sample=Path("work/TrailStats/TrailStats.xcodeproj").resolve()
    result=run("open","-g","-a",app,sample) if sample.is_dir() else run("open","-g",app)
    data=dict(openStatus=result.returncode,stderr=result.stderr[:300],instances=[])
    time.sleep(24)
    for pid in run("pgrep","-x","Xcode").stdout.splitlines():
        listing=run("lsof","-n","-P","-p",pid,"-Fn")
        lines=[line[1:] for line in listing.stdout.splitlines() if line.startswith('n')]
        if not any(str(app.resolve())+'/Contents/MacOS/Xcode' in p for p in lines):continue
        data['instances'].append(dict(bundleMatched=True,lsofStatus=listing.returncode,sampleFileOpen=any(str(sample) in filename for filename in lines),
            frameworks=sorted({x for p in lines if str(app.resolve()) in p for x in re.findall(r'/([^/]+\.framework)/',p)})))
    return data

def report(app,do_launch):
    root=app/'Contents'
    info=plistlib.loads((root/'Info.plist').read_bytes())
    env=dict(os.environ,DEVELOPER_DIR=str(root/'Developer'))
    result=run("xcrun","--sdk","iphoneos","--show-sdk-path",env=env)
    if result.returncode:raise RuntimeError(result.stderr)
    sdk=Path(result.stdout.strip())
    assert sdk.is_dir()
    tool=run("xcodebuild","-version",env=env).stdout.strip()
    label=app.stem
    print(label,tool,sdk.name,flush=True)
    exports=set((OUT/'shim.txt').read_text().split())
    items,files=load_items(root,sdk,exports,env)
    graphs=dependency_report(items,files,sdk)
    test=[]
    for fw in ("Foundation","AppKit","ServiceManagement","SwiftUI","WebKit"):
        cmd=["xcrun","--sdk","iphoneos","clang","-target","arm64-apple-ios17.0","work/mini.c","-framework",fw,"-o","work/iOS"]
        res=run(*cmd,env=env)
        test.append(dict(framework=fw,linked=res.returncode==0,stderr=res.stderr[:600]))
    # Some codesign versions mix the executable banner or trailing bytes
    # with the plist. Keep key names only.
    entitlementKeys=None
    entStatus=[]
    for placeholder in ["-",":-"]:
        ent=subprocess.run(["codesign","-d","--entitlements",placeholder,root/"MacOS"/"Xcode"],capture_output=True,timeout=20)
        entStatus.append({"exit":ent.returncode,"outputBytes":len(ent.stdout),"stderrBytes":len(ent.stderr)})
        for block in (ent.stdout,ent.stderr):
            if b"<plist" in block and b"</plist>" in block:block=block[block.index(b"<plist"):block.index(b"</plist>")+8]
            try:entitlementKeys=sorted(plistlib.loads(block).keys());break
            except Exception:pass
        if entitlementKeys is not None:break
    print("Entitlement extraction",entStatus,"keys",entitlementKeys)
    principalOwners=sorted(k for k,v in items.items() if v.get("principalExport"))
    print("Principal owners",principalOwners,"Architecture",dict(Counter(d.get("arch","unknown") for d in items.values())))
    comparison={"entitlementKeys":entitlementKeys,"principalOwners":principalOwners,"bundle":{k:info.get(k) for k in KEYS},"name":label,"sdk":sdk.name,"version":tool,
        "test":test,"count":len(items),"errors":[k for k,d in items.items() if 'error' in d or d.get('nmError')],
        "graphs":graphs,"allImages":items,
        "nibs":[str(p.relative_to(root)) for p in (root/'Resources').rglob('MainMenu.nib')],
        "host":host_control(app) if do_launch else None}
    observed=(comparison["host"] or {}).get("instances",[])
    for record in observed:
        hits={k:v for k,v in items.items() if k.split("/")[-1] in record["frameworks"] and not v.get("error") and not v.get("nmError")}
        symbolList=sorted({sym for data in hits.values() for sym in data["appkit"]})
        missing=set(symbolList)-exports
        record["comparison"]={"matched":sorted(hits),"numSymbols":len(symbolList),"missing":sorted(missing),
            "missingClasses":sum(sym.startswith("_OBJC_CLASS_") for sym in missing),
            "missingSwift":sum(sym.startswith("_$s") for sym in missing)}
        print("Observed",len(record["frameworks"]),"matched",len(hits),"AppKit",len(symbolList),"missing",len(missing))
    (OUT/(label+".json")).write_text(json.dumps(comparison,indent=2))
    print('IMAGES',len(items),'ERRORS',len(comparison['errors']),flush=True)
    for s,group in graphs.items():
        own=items[group['seed']]
        print(s,'direct missing/imports',len(own['missing']),len(own['appkit']),'candidate images',group['candidateCount'],
              'missing/imports across candidate graph',group['numMissing'],group['numAppKit'],'paths outside SDK',len(group['outsideSDK']))
    print("LINK",[(d['framework'],d['linked']) for d in test],flush=True)
    return comparison

if __name__=="__main__":
    def key(app):
        v=plistlib.loads((app/'Contents/Info.plist').read_bytes())['CFBundleShortVersionString']
        return tuple(int(x) for x in re.findall(r'\d+',v))
    installed={a.resolve() for a in Path('/Applications').glob('Xcode*.app') if (a/'Contents/MacOS/Xcode').is_file()}
    choices=sorted(installed,key=key)
    print('INSTALLED',[(app.name,key(app)) for app in choices],flush=True)
    current=Path(run('xcode-select','-p').stdout.strip()).resolve().parents[1]
    chosen=list(dict.fromkeys([current,choices[-1]]))
    for app in chosen:
        r=report(app,True)
        assert r['graphs']['main'] and r['graphs'].get('IDEKit') and r['test'][0]['linked']
        print("SDK result recorded, including any newly supported framework.")
