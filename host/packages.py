"""Host-only bundle metadata controls with no modifications to system software."""
from pathlib import Path
import hashlib, json, os, plistlib, shutil, sys
sys.path.insert(0,str(Path('scripts').resolve()))
from install import cli, run, create, digest, require
from windows_replay import text_section
from verify_packages import verify,SAMPLES

def perform(path,device=None):
    cmd=['xcrun','simctl','spawn',device] if device else []
    result=run(*cmd,path,timeout=210 if device else 110)
    raw=result.stdout+'\n'+result.stderr
    steps=[json.loads(s) for s in raw.splitlines() if s.startswith('{') and '"stage"' in s]
    return dict(steps=steps,exit=result.returncode,abort='signal 6' in raw.lower())

def body(path):return hashlib.sha256(text_section(path.read_bytes())).hexdigest()

def main():
    require(os.getenv('RUNNER_ENVIRONMENT')=='github-hosted' and cli('uname','-m')=='arm64','hosted Mac only')
    work=Path('work').resolve()
    launcher=work/'OrchidPackage'
    cli('xcrun','--sdk','macosx','clang','-target','arm64-apple-macos14.0','-fobjc-arc',
        '-framework','Foundation','-framework','AppKit','host/PackageControl.m','-o',launcher,timeout=200)
    device,spec=create()
    try:
        cli('xcrun','simctl','bootstatus',device,'-b',timeout=500)
        data=dict(launcher=digest(launcher),code=body(launcher),simulator=spec,samples={})
        for name,suffix,fields,signed in SAMPLES:
            if suffix:
                root=work/name/('OrchidPackage.'+('app' if suffix=='flat' else suffix))
                folder=root if suffix=='flat' else root/'Contents'
                exe=(folder if suffix=='flat' else folder/'MacOS')/launcher.name
                exe.parent.mkdir(parents=True)
                shutil.copy2(launcher,exe)
                pairs=dict(E=dict(CFBundleExecutable=launcher.name),T=dict(CFBundlePackageType='APPL'),
                    I=dict(CFBundleIdentifier='org.localtest.orchidpackage'),P=dict(NSPrincipalClass='NSApplication'),
                    V=dict(CFBundleName=launcher.name,CFBundleVersion='1',CFBundleShortVersionString='1.0'))
                if fields:
                    (folder/'Info.plist').write_bytes(plistlib.dumps({k:v for code in fields for k,v in pairs[code].items()}))
                if signed:
                    cli('codesign','--force','--sign','-',root)
                    cli('codesign','--verify','--strict',root)
            else:exe=launcher
            row=dict(fields=fields,layout=suffix,fullSignature=signed,hash=digest(exe),code=body(exe))
            data['samples'][name]=row
            row['host']=perform(exe)
            row['spawn']=perform(exe,device)
            row['after']=digest(exe)
            if not suffix:data['system']=row['host']['steps'][0]['system']
            Path('out/packages.json').write_text(json.dumps(data,indent=2)+'\n')
            print('PACKAGE_OBSERVED',name,row['spawn']['exit'],(row['spawn']['steps'] or [{'stage':'none'}])[-1]['stage'],flush=True)
        verify(data)
        print('PACKAGE_COMPLETE',len(data['samples']))
    finally:
        run('xcrun','simctl','shutdown',device)
        run('xcrun','simctl','delete',device)

if __name__=='__main__':main()
