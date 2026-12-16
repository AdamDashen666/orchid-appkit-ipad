"""Vary order on fresh simulators. Every executable is an identical copy of our own code."""
from pathlib import Path
import json,os,plistlib,shutil
from install import cli,run,create,digest,require
from packages import perform
from verify_order import CASES,SEQUENCES,verify

def main():
    require(os.getenv('RUNNER_ENVIRONMENT')=='github-hosted' and cli('uname','-m')=='arm64','hosted Mac only')
    root=Path('work').resolve()
    exe=root/CASES['Loose']
    cli('xcrun','--sdk','macosx','clang','-target','arm64-apple-macos14.0','-fobjc-arc',
        '-framework','Foundation','-framework','AppKit','host/PackageControl.m','-o',exe,timeout=210)
    data=dict(digest=digest(exe),cases=CASES,host={},trials=[])
    def sample(name,device=None):
        p=root/CASES[name]
        before=digest(p)
        return dict(name=name,before=before,**perform(p,device),after=digest(p))
    def save():(Path('out')/'order.json').write_text(json.dumps(data,indent=2)+'\n')
    for name,rel in CASES.items():
        p=root/rel
        if p!=exe:
            p.parent.mkdir(exist_ok=True,parents=True)
            shutil.copy2(exe,p)
        if name in ['First','Flat']:
            dst=p.parent.parent if name=='First' else p.parent
            info=dict(CFBundleExecutable=p.name,CFBundleVersion='1',CFBundleIdentifier='org.localtest.orchidorder.'+name.lower(),
                      CFBundlePackageType='APPL',NSPrincipalClass='NSApplication')
            (dst/'Info.plist').write_bytes(plistlib.dumps(info))
        data['host'][name]=sample(name)
        require(data['host'][name]['exit']==0,'host input '+name)
    data['system']=data['host']['First']['steps'][0]['system']
    save()
    for i,seq in enumerate(SEQUENCES):
        device,spec=create()
        try:
            cli('xcrun','simctl','bootstatus',device,'-b',timeout=490)
            trial=dict(device=spec,rows=[])
            data['trials'].append(trial)
            for j,name in enumerate(seq):
                row=sample(name,device)
                trial['rows'].append(row)
                save()
                print('ORDER',i,j,name,row['exit'],(row['steps'] or [{'stage':'none'}])[-1]['stage'],flush=True)
        finally:
            run('xcrun','simctl','shutdown',device)
            run('xcrun','simctl','delete',device)
    verify(data)
    print('ORDER_COMPLETE',sum(map(len,SEQUENCES)))
if __name__=='__main__':main()
