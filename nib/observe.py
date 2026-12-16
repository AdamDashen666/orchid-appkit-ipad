"""Apple binaries stay on the Mac. Emit counts and test observations only."""
import collections, json, os, plistlib, subprocess, time, re
from pathlib import Path
def inspect_nib(path):
    if path.is_dir():
        files=sorted(p for p in path.glob("*.nib") if p.is_file())
        return {'container':'directory','children':{p.name:inspect_nib(p) for p in files}}
    data=path.read_bytes()
    result={'bytes':len(data),'format':'NIBArchive' if data.startswith(b'NIBArchive') else 'other'}
    try:
        p=plistlib.loads(data)
        classes=collections.Counter()
        for obj in p.get('$objects',[]):
            if isinstance(obj,dict) and '$classname' in obj:
                classes[obj['$classname']]+=1
        result.update(format=p.get('$archiver','plist'),objectCount=len(p.get('$objects',[])),classCount=len(classes),
                      includes={s:s in classes for s in ['NSCustomObject','NSMenu','NSMenuItem','NSNibControlConnector','NSNibOutletConnector']})
    except (ValueError,TypeError,AttributeError,plistlib.InvalidFileException):
        pass
    return result

def run(*args):
    return subprocess.run(list(map(str,args)),capture_output=True,timeout=20,text=True,errors='replace')
def selected():
    return Path(run("xcode-select","-p").stdout.strip()).resolve().parents[1]
def dependencies(root):
    env={**os.environ,"DEVELOPER_DIR":str(root/"Developer")}
    def tool(*args):
        r=subprocess.run(['xcrun',*map(str,args)],capture_output=True,timeout=40,text=True,errors='replace',env=env)
        if r.returncode: raise RuntimeError(r.stderr[:340])
        return r.stdout
    data={}
    for name in ['Xcode','IDEKit','IDEFoundation','DVTKit','DVTFoundation','SourceEditor','IDESourceEditor']:
        files=([root/'MacOS/Xcode'] if name=='Xcode' else list(root.glob('*/'+name+'.framework/'+name)))
        if len(files)!=1:continue
        file=files[0]
        nm=tool('nm','-arch','arm64','-um',file)
        matches=[(m[1],m[2]) for line in nm.splitlines() if (m:=re.search(r'(\S+) \(from ([^)]*)\)',line)) and not re.search(r'\bweak\b',line)]
        strong=[sym for sym,lib in matches if lib=='AppKit']
        service=[sym for sym,lib in matches if lib=='ServiceManagement']
        processes=sorted({sym for sym,lib in matches if sym in {'_posix_spawn','_posix_spawnp','_fork','_execve','_OBJC_CLASS_$_NSTask','_OBJC_CLASS_$_NSXPCConnection','_OBJC_CLASS_$_NSXPCListener','_xpc_connection_create_mach_service'}})
        data[name]={'importsExcludingWeak':len(matches),'appkitExcludingWeak':sorted(set(strong)),'serviceManagementExcludingWeak':sorted(set(service)),
                    'swiftExcludingWeak':sum(sym.startswith('_$s') for sym,_ in matches),'processAPIs':processes}
    return data

def main():
    app=selected()
    sample=Path('work/TrailStats/TrailStats.xcodeproj').resolve()
    assert (sample/'project.pbxproj').is_file()
    root=app/'Contents'
    info=plistlib.loads((root/'Info.plist').read_bytes())
    names=['Frameworks','SharedFrameworks','PlugIns','OtherFrameworks','PrivateFrameworks','XPCServices','SystemFrameworks']
    services=[x for n in names for x in (root/n).rglob('*.xpc') if x.is_dir() and not x.is_symlink()]
    data={'version':info['CFBundleShortVersionString'],'principal':info['NSPrincipalClass'],'mainNib':info['NSMainNibFile'],
          'xpcPaths':len(services),'distinctXPCNames':len({p.name for p in services}),
          'nib':inspect_nib(root/'Resources/en.lproj/MainMenu.nib'),'images':dependencies(root),'samples':[]}
    print('XCODE_METADATA',data['version'],data['nib'],data['xpcPaths'],data['distinctXPCNames'],flush=True)
    start=time.monotonic()
    data['openReturn']=run('open','-a',app,sample).returncode
    derived=Path.home()/'Library/Developer/Xcode/DerivedData'
    for target in [2,5,9,15,24,36,50]:
        time.sleep(max(0,start+target-time.monotonic()))
        for pid in run('pgrep','-x','Xcode').stdout.split():
            display=run("lsof","-n","-P","-p",pid,"-Fn")
            paths=[k[1:] for k in display.stdout.splitlines() if k.startswith('n')]
            if str(root/'MacOS/Xcode') not in paths:continue
            windows=json.loads(run('work/windows',pid).stdout or '[]')
            state={'second':round(time.monotonic()-start,1),'windows':windows,'lsof':display.returncode,
                   'projectFileOpen':any(str(sample) in k for k in paths),
                   'sampleDerivedDataOpen':any('/DerivedData/TrailStats-' in k for k in paths),
                   'sampleDerivedData':bool(list(derived.glob('TrailStats-*'))),
                   'projectStateCreated':any(sample.rglob('*.xcuserstate')),
                   'sourceOrTargetOpen':any(str(sample.parent) in k and k.endswith(('.swift','.pbxproj')) for k in paths)}
            data['samples'].append(state)
            print('HOST_WINDOW_SAMPLE',state,flush=True)
    assert data['samples'] and not data['openReturn']
    Path('out/host-observation.json').write_text(json.dumps(data,indent=2))
if __name__=='__main__':main()
