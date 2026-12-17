"""Test registration of the principal class on a clean hosted Apple Silicon Mac.
No Apple executable is rewritten. No class instance is constructed here.
"""
from pathlib import Path
import json,os,plistlib,re
from install import cli,run,digest,require
from loader import imports,read_loads,expand
from sdk_types import app_version
from verify_provider import TARGETS
from verify_frameworks import category

def observe(client,image):
    result=run(client,image,timeout=120)
    values=[]
    for line in result.stdout.splitlines():
        if not line.startswith('PRINCIPAL_OBSERVATION '):continue
        row=json.loads(line.split(' ',1)[1])
        if 'error' in row:
            message=row.pop('error')
            row['cause']=category(message)
            missing=re.search(r'Library not loaded:\s+([^\r\n]+)',message)
            row['dependency']=Path(missing.group(1)).name if missing else ''
        values.append(row)
    return dict(exit=result.returncode,states=values,client=digest(client))

def main():
    profile=os.environ['HOST_PROFILE']
    require(os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and cli('uname','-m')=='arm64','use a clean hosted Mac')
    flags=['xcrun','--sdk','macosx','clang','-target','arm64-apple-macos14.0','-fobjc-arc','host/Principal.m','-framework','AppKit']
    work=Path('work').resolve()
    def build(name,*opts):
        path=work/name
        require(not path.exists(),'choose a clean directory')
        cli(*flags,*opts,'-o',path,timeout=120)
        cli('codesign','--verify','--strict',path)
        require('MACOS' in cli('xcrun','vtool','-show-build',path),'not a Mac control')
        return path
    client=build('Client')
    test=build('OrchidPrincipal.dylib','-DPRINCIPAL_CONTROL=1','-dynamiclib')
    payload=dict(profile=profile,system=cli('sw_vers','-productVersion'),control=observe(client,test),entries={})
    def save():
        Path('out/principal.json').write_text(json.dumps(payload,sort_keys=True,indent=2)+'\n')
    save()
    print('CONTROL',payload['control'],flush=True)
    require(payload['control']['exit']==0 and payload['control']['states'][-1]['sameClass'],'no control class')
    apps={p.resolve() for p in Path('/Applications').glob('Xcode*.app') if (p/'Contents/MacOS/Xcode').is_file()}
    symbol='_OBJC_CLASS_$_IDEApplication'
    for version in TARGETS[profile]:
        app,=[p for p in apps if app_version(p)==version]
        root=app/'Contents'
        info=plistlib.loads((root/'Info.plist').read_bytes())
        require(app.parent==Path('/Applications') and app.name.startswith('Xcode') and
                info['CFBundleIdentifier']=='com.apple.dt.Xcode' and info['NSPrincipalClass']=='IDEApplication','unknown Mac app')
        exe=(root/'MacOS/Xcode').resolve()
        ide=(root/'Frameworks/IDEKit.framework/IDEKit').resolve()
        require(root in exe.parents and ide==root/'Frameworks/IDEKit.framework/Versions/A/IDEKit','bad paths')
        images=[exe,ide]
        def hashes():return [digest(p) for p in images]
        dirs=[]
        for r in read_loads(exe)[1]:
            item=Path(expand(r,exe,exe)).resolve()
            if item.is_dir() and root in item.parents and item not in dirs:dirs.append(item)
        for name in ['SharedFrameworks','Frameworks']:
            d=(root/name).resolve()
            require(root in d.parents and d.is_dir(),'invalid local framework directory')
            if d not in dirs:dirs.append(d)
        require(2<=len(dirs)<=12,'unexpected client path list')
        search=[f for p in dirs for f in ('-Xlinker','-rpath','-Xlinker',str(p))]
        paired=build('Against-'+version,*search)
        require([str(p) for p in dirs]==[s for s in read_loads(paired)[1] if s.startswith(str(root)+'/')],'bad client')
        direct=imports(cli('xcrun','nm','-arch','arm64','-um',exe,timeout=90))
        export=cli('xcrun','nm','-arch','arm64','-gUj',ide,timeout=120).splitlines()
        data=dict(before=hashes(),principal=info['NSPrincipalClass'],mainNib=info.get('NSMainNibFile',''),
                  roots=[str(d.relative_to(root)) for d in dirs],required=any(n==symbol for _,n,_ in direct),
                  exported=symbol in export)
        payload['entries'][version]=data
        for mode,probe in [('base',client),('paired',paired)]:
            obs=observe(probe,ide)
            data[mode]=obs
            print('PRINCIPAL_RESULT',version,mode,json.dumps(obs,sort_keys=True,separators=(',',':')),flush=True)
            save()
        data['after']=hashes()
        require(data['before']==data['after'],'changed input')
        save()
    print('PRINCIPAL_RECORDS',profile,len(payload['entries']),flush=True)
if __name__=='__main__':main()
