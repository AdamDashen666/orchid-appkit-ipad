"""Use only unmodified, preinstalled Xcode libraries on an ephemeral Apple Silicon Mac.
No framework editing, copied libraries, custom load paths, policy changes or private calls.
Each ordinary dlopen request executes in an independent simulator process.
"""
from pathlib import Path
import json,os,plistlib,re
from install import run,cli,create,require
from preflight import WORK,OUT,sha,sdk_build
from sdk_types import app_version,newest
from verify_frameworks import CONTROLS,LIBRARIES,category,validate
def main():
    require(os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and cli('uname','-m')=='arm64','hosted ARM Mac only')
    base=Path(cli('xcode-select','-p')).resolve().parents[1]
    sdk_build('mac','macosx','arm64-apple-macos14.0')
    sdk_build('sim','iphonesimulator','arm64-apple-ios17.0-simulator')
    probe=WORK/'FrameworkOpen'
    cli('xcrun','--sdk','iphonesimulator','clang','-target','arm64-apple-ios17.0-simulator',
        '-fobjc-arc','host/FrameworkOpen.m','-framework','Foundation','-o',probe,timeout=180)
    cli('codesign','--verify','--strict',probe)
    require('IOSSIMULATOR' in cli('xcrun','vtool','-show-build',probe),'unexpected loader platform')
    samples=[('control',WORK/name) for name in CONTROLS]
    sources={}
    apps=list(dict.fromkeys((base,newest())))
    installed=sorted({q.resolve() for q in Path('/Applications').glob('Xcode*.app')
                      if (q/'Contents/MacOS/Xcode').is_file()})
    print('FRAMEWORK_INVENTORY',[(p.name,app_version(p)) for p in installed],flush=True)
    if app_version(base).startswith('27.') and not any(app_version(p)=='27.2' for p in apps):
        variants=[p for p in installed if app_version(p)=='27.2']
        if len(variants)==1:apps.append(variants[0])
        else:print('FRAMEWORK_NO_UNIQUE_27_2',len(variants),flush=True)
    for app in apps:
        version=app_version(app)
        require(version not in sources,'duplicate version, require independent build ID')
        root=app/'Contents'
        require(app.parent==Path('/Applications') and app.name.startswith('Xcode') and
                plistlib.loads((root/'Info.plist').read_bytes())['CFBundleIdentifier']=='com.apple.dt.Xcode','unknown app')
        sources[version]=root/'MacOS/Xcode'
        for name in LIBRARIES:
            libs=[root/part/(name+'.framework')/name for part in ('Frameworks','SharedFrameworks')]
            paths=[p.resolve() for p in libs if p.is_file()]
            require(len(paths)==1 and root in paths[0].parents,'unexpected library')
            samples.append((version,paths[0]))
    exercise(samples,sources,probe)

def exercise(samples,sources,probe,libraries=None,reference=None):
    device,spec=create()
    try:
        cli('xcrun','simctl','bootstatus',device,'-b',timeout=520)
        data=dict(device=spec,originals={v:dict(sha=sha(path)) for v,path in sources.items()},observations=[])
        if reference is not None:data['reference']=reference
        def save():(OUT/'read.json').write_text(json.dumps(data,indent=2)+'\n')
        for version,p in samples:
            row=dict(version=version,name=p.name,sha=sha(p) if p.is_file() else None)
            data['observations'].append(row)
            save()
            # A newly booted runtime can stall before even entering main on
            # the first launch. Retry our own known positive control only.
            # Each system image gets exactly one request, even on timeout.
            control=version=='control' and p.name==CONTROLS[0]
            for limit in ((280,240) if control else (165,)):
                res=run('xcrun','simctl','spawn',device,probe,p,timeout=limit)
                row.setdefault('attempts',[]).append(res.returncode)
                save()
                if res.returncode!=124:break
                print('FRAMEWORK_TIMEOUT',version,p.name,limit,flush=True)
            row['status']=res.returncode
            row['final']=sha(p) if p.is_file() else None
            for s in res.stdout.splitlines():
                if not s.startswith('{'):continue
                record=json.loads(s)
                if 'stage' not in record:continue
                if 'error' in record:
                    error=record['error'].replace(str(WORK),'<lab>').replace(str(Path.home()),'<home>')
                    error=re.sub(r'(?i)[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}','<uuid>',error)
                    record['error']=error[:2000]
                row[record['stage']]=record
            save()
            if res.returncode or 'after' not in row:
                print('INCOMPLETE_REQUEST',version,p.name,res.returncode,flush=True)
                continue
            a,b=row['before'],row['after']
            print('FRAMEWORK_OPEN',version,p.name,a['preflight'],b['opened'],b['principal'],category(b['error']),flush=True)
        for v,path in sources.items():data['originals'][v]['after']=sha(path)
        save()
        validate(data,libraries=libraries)
        print('FRAMEWORK_COMPLETE',len(samples))
    finally:
        run('xcrun','simctl','shutdown',device)
        run('xcrun','simctl','delete',device)
if __name__=='__main__':main()
