"""Preflight every image in the two-root closure and unindexed system paths.
The Apple files stay in their installation on the temporary Mac. Only the
existing framework names, observations and hashes are written to the report.
"""
from pathlib import Path
from install import cli, run, create, require
from preflight import OUT, WORK, sha, sdk_build, observe
from sdk_types import app_version,newest
import re, os, json, collections, plistlib

def flat(s):
    return re.sub(r'\.framework/Versions/[^/]+/','.framework/',s)

def entries(app):
    ver=app_version(app)
    require(app.parent==Path('/Applications'),'unexpected application')
    root=app/'Contents'
    require(plistlib.loads((root/'Info.plist').read_bytes())['CFBundleIdentifier']=='com.apple.dt.Xcode','wrong bundle')
    file=OUT/f'loader-{ver}.json'
    d=json.loads(file.read_bytes())
    paths=d['paths']
    require(2<len(paths)<400 and 'MacOS/Xcode' in paths and d['summary']['version']==ver,'graph mismatch')
    result=[]
    for key,meta in sorted(paths.items()):
        path=(root/key).resolve()
        require(path.is_file() and path==root/key and root in path.parents,'bundle file mismatch')
        result.append((path,dict(kind='bundle',key=key,arch=meta['arch'],hash=sha(path))))
    require(not d['summary']['unresolvedRelative'],'unresolved relative references')
    for name in sorted(set(d['missingPaths'])):
        require(name.startswith(('/System/Library/','/usr/lib/')) and '..' not in Path(name).parts,'unexpected system load')
        for key,kind in [(name,'declared'),(flat(name),'flat')]:
            result.append((Path(key),dict(key=name,kind=kind,changed=flat(name)!=name)))
    return ver,sha(file),result

def block(args,items,sim,side):
    meta=observe(args,[path for path,_ in items],sim)
    require(len(meta['checks'])==len(items),'wrong number of checks')
    for (_,entry),value in zip(items,meta['checks']):
        entry[side]=value
    return meta['system']

def main():
    require(os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and cli('uname','-m')=='arm64','ephemeral Apple silicon Mac required')
    active=Path(cli('xcode-select','-p')).resolve().parents[1]
    mac,maclib=sdk_build('mac','macosx','arm64-apple-macos14.0')
    sim,simlib=sdk_build('sim','iphonesimulator','arm64-apple-ios17.0-simulator')
    absent=WORK/'MissingControl.dylib'
    require(not absent.exists(),'control file present')
    inputs=[entries(a) for a in dict.fromkeys((active,newest()))]
    device,spec=create()
    try:
        cli('xcrun','simctl','bootstatus',device,'-b',timeout=440)
        for version,graph,items in inputs:
            controls=[(p,dict(kind='control',key=p.name)) for p in (maclib,simlib,absent)]
            allitems=controls+items
            hosts=set()
            systems=set()
            for i in range(0,len(allitems),30):
                group=allitems[i:i+30]
                hosts.add(block([mac],group,False,'mac'))
                systems.add(block(['xcrun','simctl','spawn',device,sim],group,True,'mobile'))
                print('CHECKED_BATCH',version,i,len(group),flush=True)
            require(len(hosts)==len(systems)==1 and hosts!=systems,'command environment changed')
            for path,row in items:
                if row['kind']=='bundle':
                    row['finalHash']=sha(path)
                    require(row['hash']==row['finalHash'],'unexpected file change')
            # Compare with the previous same-host runs, including their
            # cross-target control, before interpreting the rest of the batch.
            modern=spec['platform']=='27.2' and next(iter(hosts)).startswith('Version 27.')
            for side,expect in [('mac',[True,modern,False]),('mobile',[modern,True,False])]:
                require([d[side]['preflight'] for p,d in controls]==expect,'unexpected loader controls')
            values=[d for p,d in allitems]
            report=dict(version=version,device=spec,graph=graph,host=next(iter(hosts)),simulator=next(iter(systems)),rows=values)
            (OUT/f'closure-{version}.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
            for kind in ('bundle','declared','flat'):
                subset=[r for r in values if r['kind']==kind]
                print('CLOSURE_PREFLIGHT',version,kind,len(subset),'host',sum(r['mac']['preflight'] for r in subset),
                    'simulator',sum(r['mobile']['preflight'] for r in subset),
                    'reasons',dict(collections.Counter(r['mobile']['category'] for r in subset)),flush=True)
            print('CLOSURE_COMPLETE',version,len(values),flush=True)
    finally:
        run('xcrun','simctl','shutdown',device)
        run('xcrun','simctl','delete',device)
if __name__=='__main__':main()
