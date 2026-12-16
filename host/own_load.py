"""Measure actual dlopen and execution on self-built controls only.
Same source, three levels of framework dependency, two targets, two clients.
Each call gets its own process so an image cache cannot affect the next case.
"""
from pathlib import Path
from install import cli,run,create,require
from preflight import WORK,OUT,sha,sdk_build
from sdk_types import app_version
import os,json,subprocess,re,sys
from verify_own import NAMES,verify

def main():
    require(cli('uname','-m')=='arm64' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted','temporary hosted Mac required')
    clients={}
    for key,sdk,target in [('mac','macosx','arm64-apple-macos14.0'),('sim','iphonesimulator','arm64-apple-ios17.0-simulator')]:
        cmd=['xcrun','--sdk',sdk,'clang','-O2','-target',target,'-Wall','-Wextra','-Werror']
        client=WORK/('Observe-'+key)
        cli(*cmd,'host/OwnLoad.c','-o',client,timeout=180)
        cli('codesign','--verify','--strict',client)
        clients[key]=client
        # Use exactly the same two simple images as the preflight-only experiment.
        sdk_build(key,sdk,target)
        mac=key=='mac'
        for ui in [False,True]:
            name=NAMES[(5 if ui else 3)+(0 if mac else 1)]
            flags=['-framework','AppKit' if mac else 'UIKit'] if ui else []
            cli(*cmd,'-dynamiclib','-install_name','@rpath/'+name,'-fobjc-arc','-DUI_CASE='+str(int(ui)),
                'host/OwnSDK.m','-framework','Foundation',*flags,'-o',WORK/name,timeout=180)
            cli('codesign','--verify','--strict',WORK/name)
    meta=[]
    for n in NAMES:
        path=WORK/n
        if n=='MissingControl.dylib':
            require(not path.exists(),'control path exists')
            meta.append(dict(name=n))
            continue
        loads=cli('xcrun','otool','-L',path)
        deploy=cli('xcrun','vtool','-show-build',path)
        plat=re.findall(r'^\s*platform\s+(\S+)',deploy,re.M)
        require(len(plat)==1,'missing build platform')
        meta.append(dict(name=n,hash=sha(path),platform=plat[0],
                         dependencies=[s.split(' (compatibility')[0].strip() for s in loads.splitlines()[2:]]))
    device,spec=create()
    try:
        cli('xcrun','simctl','bootstatus',device,'-b',timeout=480)
        report=dict(device=spec,inputs=meta,mac={},sim={},host=cli('sw_vers','-productVersion'),xcode=app_version(Path(cli('xcode-select','-p')).resolve().parents[1]))
        def save():(OUT/'own-load.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
        save()
        for k in ['mac','sim']:
            for i,name in enumerate(NAMES):
                args=[str(clients[k]),str(i)]
                if k=='sim':args=['xcrun','simctl','spawn',device]+args
                res=run(*args,timeout=200)
                if res.returncode:
                    print('PROBE_EXIT',k,name,res.returncode,res.stderr[-240:],flush=True)
                require(res.returncode==0,'client did not complete')
                row=json.loads(res.stdout)
                report[k][name]=row
                print('OWN_LOAD',k,name,row['preflight'],row['opened'],row['reason'],row['answer'],flush=True)
                save()
        for v in meta:
            if v.get('hash'):
                v['finalHash']=sha(WORK/v['name'])
        save()
        verify(report)
        print('OWN_COMPLETE',len(NAMES)*2,flush=True)
    finally:
        run('xcrun','simctl','shutdown',device)
        run('xcrun','simctl','delete',device)
if __name__=='__main__':main()
