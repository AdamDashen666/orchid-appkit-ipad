"""Read-only Mac bundle walk with the reference SDK index and independent nm checks.

Use at most one resolved path per image, retaining the first parent chain.
This approximates a breadth-first launch. It does not emulate dyld shared caches,
environment overrides, plug-in loading, runtime selectors, policy or ABI.
"""
from pathlib import Path
import os,sys,subprocess,re,json,plistlib,collections,hashlib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
sys.path.insert(0,str(ROOT/'reference/tools'))
from desktop_report import normalize,scan_commands,OPTIONAL

def require(ok,reason):
    if not ok:raise ValueError(reason)

def tool(*args):
    return subprocess.run(['xcrun',*map(str,args)],capture_output=True,text=True,errors='replace',timeout=90,check=True).stdout

def expand(item,loader,executable):
    for prefix,where in (('@loader_path',loader.parent),('@executable_path',executable.parent)):
        if item==prefix or item.startswith(prefix+'/'):
            return os.path.normpath(str(where)+item[len(prefix):])
    return item

def resolve(path,loader,executable,dirs,bundle):
    if path.startswith('@rpath/'):
        paths=[os.path.join(d,path[7:]) for d in dirs if d.startswith('/')]
    else:
        paths=[expand(path,loader,executable)]
    for p in paths:
        candidate=Path(p)
        if not candidate.is_absolute():continue
        # Record a match only if the real file and all intermediate symlinks resolve in the app.
        if bundle not in candidate.parents:continue
        real=candidate.resolve()
        if bundle in real.parents and real.is_file():return real
    return None

def imports(nm):
    records=[]
    for line in nm.splitlines():
        match=re.search(r'(\S+) \(from ([^)]+)\)\s*$',line)
        if not match:continue
        sym,owner=match.groups()
        if owner.startswith('<'):continue
        records.append((owner,sym,'weak' in line[:match.start()]))
    return records

def aliases(path):
    base=Path(path).name
    return {base,base.removesuffix('.dylib'),base.split('.')[0]}

def lookup(path,idx):
    norm=normalize(path)
    if norm in idx.names:return norm
    if norm.startswith('@rpath/libswift'):
        candidate='/usr/lib/swift/'+norm[7:]
        if candidate in idx.names:return candidate
    return None

def slice_arch(image):
    arches=tool('lipo','-archs',image).split()
    require('arm64' in arches or 'arm64e' in arches,'no ARM64 slice for '+image.name)
    return 'arm64' if 'arm64' in arches else 'arm64e'

def read_loads(image,arch='arm64'):
    links,search=scan_commands(tool('otool','-arch',arch,'-l',image))
    require(links,'no '+arch+' load commands for '+image.name)
    return links,search

def links_test():
    # Every reference below is linked into our own tiny program. Nothing is installed or run.
    tests=[
        ('control','_NSLog',['Foundation']),
        ('negative','_OrchidNoSuchExternalSymbol',['Foundation']),
        ('application','_NSApplicationMain',['Foundation','UIKit']),
        ('applicationClass','_OBJC_CLASS_$_NSApplication',['Foundation','UIKit']),
        ('alert','_OBJC_CLASS_$_NSAlert',['Foundation','UIKit']),
        ('service','_OBJC_CLASS_$_SMAppService',['Foundation']),
        ('principal','_OBJC_CLASS_$_IDEApplication',['Foundation','UIKit']),
        ('task','_OBJC_CLASS_$_NSTask',['Foundation']),
        ('connection','_OBJC_CLASS_$_NSXPCConnection',['Foundation']),
        ('spawn','_posix_spawn',[]),
        ('text','_OBJC_CLASS_$_NSTextStorage',['Foundation','UIKit']),
        ('font','_NSFontAttributeName',['Foundation','UIKit']),
        ('style','_OBJC_CLASS_$_NSParagraphStyle',['Foundation','UIKit'])]
    records={}
    for label,symbol,frameworks in tests:
        src='extern char dependency __asm__("'+symbol+'");\nconst void *volatile anchor=&dependency;\nint main(void){return anchor==0;}\n'
        arg=['xcrun','--sdk','iphoneos','clang','-target','arm64-apple-ios17.0','-x','c','-','-o','work/link-test']
        for name in frameworks:arg+=['-framework',name]
        proc=subprocess.run(arg,input=src,capture_output=True,text=True,timeout=30)
        if proc.returncode:
            require('Undefined symbols' in proc.stderr or 'undefined symbol' in proc.stderr,proc.stderr[:600])
        records[label]=dict(symbol=symbol,frameworks=frameworks,linked=proc.returncode==0,
                            error=proc.stderr[:380].replace(str(ROOT),'(lab)'))
    require(records["control"]["linked"] and not records["negative"]["linked"],"bad linker controls")
    return records

def analyze(app):
    from gap import IOSIndex,SDK,imports as refimports
    root=(app/'Contents').resolve()
    version=plistlib.loads((root/'Info.plist').read_bytes())['CFBundleShortVersionString']
    exe=(root/'MacOS/Xcode').resolve()
    ide=(root/'Frameworks/IDEKit.framework/IDEKit').resolve()
    require(ide.is_file() and exe.is_file(),'IDEKit location')
    print('INDEX',version,Path(SDK).name,flush=True)
    index=IOSIndex()
    require(len(index.names)>50 and '_NSLog' in index.owners,'incomplete reference index')
    ref_count={}
    for image in [exe,ide]:
        ref={(owner,sym) for owner,sym,weak in refimports(str(image)) if not owner.startswith('<')}
        ind={(owner,sym) for owner,sym,weak in imports(tool('nm','-arch','arm64','-um',image))}
        ref_count[image.name]={'upstream':len(ref),'independent':len(ind),'intersection':len(ref&ind),
                               'upstreamSymbols':len({x[1] for x in ref}),'commonSymbols':len({x[1] for x in ref}&{x[1] for x in ind})}
    print('IMPORT_CROSSCHECK',ref_count,flush=True)
    graph={}
    missing=set()
    system=set()
    weak=set()
    found_relative={}
    uncertain=set()
    absent=collections.defaultdict(set)
    other=collections.defaultdict(set)
    strong_appkit=set()
    all_appkit=set()
    combined=set()
    queue=collections.deque([(exe,(),None),(ide,tuple(expand(s,exe,exe) for s in read_loads(exe)[1]),'@principal')])
    while queue:
        image,inherited,parent=queue.popleft()
        key=image.relative_to(root).as_posix()
        if key in graph:continue
        require(len(graph)<400,'unexpectedly large graph')
        arch=slice_arch(image)
        deps,rpaths=read_loads(image,arch)
        dirs=tuple(dict.fromkeys([expand(p,image,exe) for p in rpaths]+list(inherited)))
        internal={}
        outside=[]
        optional=[]
        owners=collections.defaultdict(set)
        for cmd,path in deps:
            if cmd in OPTIONAL:
                optional.append(path)
                weak.add(path)
                continue
            target=resolve(path,image,exe,dirs,root)
            if target:
                queue.append((target,dirs,key))
                internal[path]=target.relative_to(root).as_posix()
                if path.startswith('@'):found_relative[path]=internal[path]
            else:
                match=lookup(path,index)
                if match:system.add(match)
                else:
                    outside.append(path)
                    missing.add(path)
            for name in aliases(path):
                owners[name].add(None if target else path)
        stats=collections.Counter()
        required=set()
        for name,sym,isweak in imports(tool('nm','-arch',arch,'-um',image)):
            if name=='AppKit':all_appkit.add(sym)
            if isweak:
                stats['weakSymbol']+=1
                continue
            if name=='AppKit':strong_appkit.add(sym)
            paths=owners.get(name,set())
            if not paths:
                if any(name in aliases(p) for p in optional):stats['weakLibrary']+=1
                else:
                    stats['unassigned']+=1
                    uncertain.add(name)
                continue
            if len(paths)!=1:
                stats['ambiguous']+=1
                uncertain.add(name)
                continue
            path=next(iter(paths))
            if path is None:
                stats['internal']+=1
                continue
            combined.add((name,sym))
            candidate=lookup(path,index)
            if candidate and index.provides(candidate,sym):
                stats['sameProvider']+=1
            elif sym in index.owners:
                other[name].add(sym)
                stats['otherProvider']+=1
            else:
                absent[name].add(sym)
                stats['absent']+=1
                required.add((name,sym))
        graph[key]=dict(parent=parent,arch=arch,internal=internal,unmatched=sorted(set(outside)),optional=optional,
                        symbolOccurrences=dict(stats),absentPairs=len(required))
        if len(graph)%20==0:print('RESOLVED',len(graph),key,flush=True)
    require(any(p.endswith('/IDEFoundation') for p in graph),'IDEFoundation was not resolved')
    require(any(p.endswith('/DVTFoundation') for p in graph),'DVTFoundation was not resolved')
    per_name=lambda source:{k:len(v) for k,v in sorted(source.items())}
    summary=dict(version=version,sdk=Path(SDK).name,images=len(graph),internalEdges=sum(len(x['internal']) for x in graph.values()),
                 sdkLibraries=len(index.names),matchedLibraries=len(system),unmatchedPaths=len(missing),
                 unresolvedRelative=sorted(s for s in missing if s.startswith('@')),
                 systemPairs=len(combined),otherProviderPairs=sum(map(len,other.values())),
                 missingPairs=sum(map(len,absent.values())),appkitNames=len(all_appkit),
                 appkitStrongNames=len(strong_appkit),optionalPathNames=len(weak))
    summary['architectures']=dict(collections.Counter(v['arch'] for v in graph.values()))
    print('APPLE_HOST_LOADER_RESULT',summary,flush=True)
    report=dict(summary=summary,paths=graph,relativeResolutions=found_relative,missingPaths=sorted(missing),
                unresolvedImportOwners=sorted(uncertain),missingByOwner=per_name(absent),otherByOwner=per_name(other),
                importAudit=ref_count,link=links_test(),appkit=sorted(all_appkit),appkitRequired=sorted(strong_appkit),
                appkitWithOtherSDKProvider=sorted(other['AppKit']),appkitWithoutSDKProvider=sorted(absent['AppKit']))
    Path('out',f'loader-{version}.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print('LINK_CONTROLS',[(k,v['linked']) for k,v in report['link'].items()],flush=True)

def main():
    if len(sys.argv)>1:
        analyze(Path(sys.argv[1]))
        return
    installed={p.resolve() for p in Path('/Applications').glob('Xcode*.app') if (p/'Contents/MacOS/Xcode').is_file()}
    def key(app):
        v=plistlib.loads((app/'Contents/Info.plist').read_bytes())['CFBundleShortVersionString']
        return tuple(map(int,re.findall(r'\d+',v)))
    current=Path(subprocess.check_output(['xcode-select','-p'],text=True).strip()).resolve().parents[1]
    for app in dict.fromkeys([current,max(installed,key=key)]):
        env=dict(os.environ,DEVELOPER_DIR=str(app/'Contents/Developer'))
        subprocess.run([sys.executable,'-u',__file__,str(app)],env=env,check=True)

if __name__=='__main__':main()
