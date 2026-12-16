"""Read-only dyld preflight of the unmodified installed launcher and its frameworks.
The positive and negative link inputs are different builds of the same C source.
A positive preflight is not evidence of resolution of dependent libraries.
"""
from pathlib import Path
import hashlib,json,os,plistlib,re
from install import run,cli,create,require
from sdk_types import app_version,newest

OUT=Path('out')
WORK=Path('work').resolve()
FIXTURES=['IDEKit','IDEFoundation','DVTFoundation','DVTKit','DVTSystemPrerequisites','DVTSystemPrerequisitesUI']

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as stream:
        for piece in iter(lambda:stream.read(1024**2),b''):h.update(piece)
    return h.hexdigest()

def sdk_build(target,sdk,triple):
    flags=('xcrun','--sdk',sdk,'clang','-target',triple)
    test=WORK/('Test-'+target)
    library=WORK/('Control-'+target+'.dylib')
    cli(*flags,'-fobjc-arc','host/Preflight.m','-framework','Foundation','-o',test,timeout=140)
    cli(*flags,'-dynamiclib','host/PreflightControl.c','-install_name','@rpath/'+library.name,'-o',library,timeout=140)
    for filename in (test,library):cli('codesign','--verify','--strict',filename)
    return test,library

def observe(args,paths,sim):
    result=run(*args,*paths,timeout=270)
    require(result.returncode==0,'preflight command '+str(result.returncode)+' '+result.stderr[:350])
    d=json.loads(result.stdout)
    require(bool(d['simulator'])==sim and [t['name'] for t in d['checks']]==[p.name for p in paths],'unrelated test body')
    for item in d['checks']:
        msg=item['error'].replace(str(WORK),'<lab>').replace(str(Path.home()),'<home>')
        # Classify before clipping. A long framework path can truncate the reason.
        categories=[('platform','incompatible platform'),('architecture','missing compatible arch'),
                    ('architecture','incompatible arch'),('architecture','no matching architecture'),
                    ('signature','code signature'),('format','not a mach-o'),('absent','no such file')]
        item['category']='accepted' if item['preflight'] else next((a for a,b in categories if b in msg.lower()),'other')
        item['error']=re.sub(r'[a-fA-F0-9]{8}-(?:[a-fA-F0-9]{4}-){3}[a-fA-F0-9]{12}','<uuid>',msg)[:600]
        require(item['loadedBefore']==item['loadedAfter'],'unexpected new image')
    return d

def main():
    require(os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and cli('uname','-m')=='arm64','ephemeral ARM64 Mac only')
    active=Path(cli('xcode-select','-p')).resolve().parents[1]
    mac,maclib=sdk_build('mac','macosx','arm64-apple-macos14.0')
    sim,simlib=sdk_build('sim','iphonesimulator','arm64-apple-ios17.0-simulator')
    absent=WORK/'MissingControl.dylib'
    require(not absent.exists(),'negative control exists')
    cases=[]
    def add(version,path):
        cases.append((version,path.resolve()))
    for p in [maclib,simlib,absent]:add('control',p)
    for xcode in dict.fromkeys((active,newest())):
        root=xcode/'Contents'
        info=plistlib.loads((root/'Info.plist').read_bytes())
        require(xcode.parent==Path('/Applications') and info['CFBundleIdentifier']=='com.apple.dt.Xcode','unexpected installation')
        version=app_version(xcode)
        add(version,root/'MacOS/Xcode')
        for key in FIXTURES:
            paths=[root/base/(key+'.framework')/key for base in ('Frameworks','SharedFrameworks')]
            found=[p for p in paths if p.is_file()]
            require(len(found)<=1,'ambiguous fixture')
            if found:
                require(root in found[0].resolve().parents,'out of bundle framework')
                add(version,found[0])
            else:require(key.startswith('DVTSystemPrerequisites'),'missing expected fixture '+key)
    paths=[p for _,p in cases]
    entries=[dict(version=v,image=p.name,hash=sha(p) if p.is_file() else None,
                  archs=cli('lipo','-archs',p).split() if p.is_file() else []) for v,p in cases]
    host=observe([mac],paths,False)
    meta=dict(inputs=entries,mac=host)
    def save():(OUT/'preflight.json').write_text(json.dumps(meta,indent=2,sort_keys=True)+'\n')
    save()
    device,spec=create()
    try:
        cli('xcrun','simctl','bootstatus',device,'-b',timeout=420)
        meta['device']=spec
        mobile=observe(['xcrun','simctl','spawn',device,sim],paths,True)
        meta['mobile']=mobile
        save()
        require(mobile['system']!=host['system'],'not a simulator result')
        require(host['checks'][0]['preflight'] and mobile['checks'][1]['preflight'],'native controls must be accepted')
        for d in [host,mobile]:
            require(not d['checks'][2]['preflight'] and not d['checks'][2]['readable'],'missing-file control')
        for i,((v,p),row) in enumerate(zip(cases,entries)):
            row['finalHash']=sha(p) if p.is_file() else None
            require(row['hash']==row['finalHash'],'changed input')
            print('PREFLIGHT',v,p.name,'host',host['checks'][i]['preflight'],'sim',mobile['checks'][i]['preflight'],
                  'readable',mobile['checks'][i]['readable'],flush=True)
        save()
        print('PREFLIGHT_COMPLETE',len(paths))
    finally:
        run('xcrun','simctl','shutdown',device)
        run('xcrun','simctl','delete',device)
if __name__=='__main__':main()
