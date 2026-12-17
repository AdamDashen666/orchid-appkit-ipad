"""Resolve the direct launcher's first-launch provider on the host, with no private call.
Use two disposable macOS clients per library. Never edit an Apple binary or set loader environment variables.
"""
from pathlib import Path
import os,subprocess,re,json,plistlib
from install import cli,run,digest,require
from sdk_types import app_version
from loader import imports,read_loads
from verify_frameworks import category
from verify_provider import TARGETS,NAME,SYMBOL,inspect

OUT=Path('out')
WORK=Path('work').resolve()

def observe(client,path):
    result=run(client,path,timeout=180)
    output=dict(status=result.returncode)
    for line in result.stdout.splitlines():
        if not line.startswith('{"'):continue
        record=json.loads(line)
        if 'preflight' not in record:continue
        require('check' not in output,'duplicate response')
        error=record.pop('error')
        record['cause']=category(error)
        missing=re.search(r'Library not loaded:\s+([^\r\n]+)',error)
        record['dependency']=Path(missing.group(1)).name if missing else ''
        output['check']=record
    return output

def main():
    profile=os.environ['HOST_PROFILE']
    require(os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and cli('uname','-m')=='arm64','use a fresh ARM Mac')
    test=WORK/'ProviderControl.dylib'
    client=WORK/'Provider'
    source=WORK/'Example.c'
    source.write_text('int OrchidProviderControl(void) { return 42; }\n')
    flags=('xcrun','--sdk','macosx','clang','-target','arm64-apple-macos14.0')
    cli(*flags,'-dynamiclib',source,'-o',test,timeout=120)
    cli(*flags,'-fobjc-arc','host/Provider.m','-framework','Foundation','-o',client,timeout=120)
    for image in (client,test):
        cli('codesign','--verify','--strict',image)
        require('MACOS' in cli('xcrun','vtool','-show-build',image),'not a Mac control')
    info=dict(profile=profile,host=cli('sw_vers','-productVersion'),control=observe(client,test),records={})
    def save():(OUT/'provider.json').write_text(json.dumps(info,indent=2,sort_keys=True)+'\n')
    save()
    installed=sorted({p.resolve() for p in Path('/Applications').glob('Xcode*.app') if (p/'Contents/MacOS/Xcode').is_file()})
    print('HOST_INVENTORY',profile,[(p.name,app_version(p)) for p in installed],flush=True)
    for version in TARGETS[profile]:
        apps=[p for p in installed if app_version(p)==version]
        require(len(apps)==1,'need one installed copy for '+version)
        app=apps[0]
        root=app/'Contents'
        plist=plistlib.loads((root/'Info.plist').read_bytes())
        require(app.parent==Path('/Applications') and app.name.startswith('Xcode') and
                plist['CFBundleIdentifier']=='com.apple.dt.Xcode','unexpected package')
        launcher=root/'MacOS/Xcode'
        provider=(root/'SharedFrameworks'/(NAME+'.framework')/NAME).resolve()
        require(root in provider.parents and provider.is_file(),'bad provider path')
        images=[launcher,provider]
        row=dict(before=[digest(p) for p in images],slices=[cli('xcrun','lipo','-archs',p).split() for p in images])
        imported=imports(cli('xcrun','nm','-arch','arm64','-um',launcher,timeout=90))
        row['required']=sorted(name for owner,name,weak in imported if owner==NAME and not weak)
        row['strongCount']=len({name for owner,name,weak in imported if not weak})
        arch='arm64' if 'arm64' in row['slices'][1] else 'arm64e'
        row['exportsAddress']=SYMBOL in cli('xcrun','nm','-arch',arch,'-gUj',provider,timeout=90).splitlines()
        info['records'][version]=row
        save()
        status=subprocess.run(['xcodebuild','-checkFirstLaunchStatus'],env=dict(os.environ,DEVELOPER_DIR=str(root/'Developer')),
                              timeout=180,capture_output=True)
        row['checkStatus']=status.returncode
        row['mac']=observe(client,provider)
        # Only our second test client has LC_RPATH entries for this preinstalled Xcode.
        # Use the same open flags and symbol checks without invoking either function.
        paired=WORK/('Paired-'+version)
        paths=[root/'SharedFrameworks',root/'Frameworks']
        require(all(p.is_dir() and root in p.resolve().parents for p in paths),'unexpected directories')
        search=[f for p in paths for f in ('-Xlinker','-rpath','-Xlinker',str(p))]
        cli(*flags,'-fobjc-arc','host/Provider.m','-framework','Foundation',*search,'-o',paired,timeout=120)
        cli('codesign','--verify','--strict',paired)
        _,actual=read_loads(paired)
        require([str(p) for p in paths]==[s for s in actual if s.startswith(str(root)+'/')],'unmatched client')
        row['roots']=[p.name for p in paths]
        row['paired']=observe(paired,provider)
        row['after']=[digest(p) for p in images]
        print('MAC_PROVIDER',version,row['slices'],row['required'],row['checkStatus'],row['mac'],row['paired'],flush=True)
        save()
    inspect(OUT)
if __name__=='__main__':main()
