"""Link new reference tables with the two actual AppKitShims packaged by Orchid.
No Apple IDE code is copied. The client inspects addresses and does not call those APIs.
"""
import os,sys,re,plistlib,tarfile,zipfile,hashlib,json
from pathlib import Path
from install import cli,require,digest
from sdk_types import newest,app_version
from link_study import WORK,OUT,needed,resolve,flags,interactive,probe,SYMBOL

PARTS=['AppKitShim','Info.plist','_CodeSignature/CodeResources']
ROOT='Payload/Orchid.app/Frameworks/AppKitShim.framework/'

def extract(sdk,archive,expected):
    require(re.fullmatch('[0-9a-f]{64}',expected) and archive.is_file() and archive.stat().st_size<600000000 and
            digest(archive)==expected,'different editor artifact')
    simulator=sdk=='iphonesimulator'
    source=('work/iphonesimulator/' if simulator else '')+ROOT
    members={}
    if simulator:
        with tarfile.open(archive,'r:') as tar:
            for item in tar.getmembers():
                if not item.name.startswith(source) or item.isdir():continue
                rel=item.name[len(source):]
                require(item.isfile() and rel in PARTS and rel not in members and 0<item.size<2000000,'unexpected simulator file')
                members[rel]=tar.extractfile(item).read()
    else:
        with zipfile.ZipFile(archive) as z:
            for entry in z.infolist():
                if not entry.filename.startswith(source) or entry.is_dir():continue
                rel=entry.filename[len(source):]
                require(rel in PARTS and rel not in members and 0<entry.file_size<2000000,'unexpected device file')
                members[rel]=z.read(entry)
    require(set(members)==set(PARTS),'unrecognized framework')
    info=plistlib.loads(members['Info.plist'])
    require(info['CFBundleExecutable']=='AppKitShim' and info['CFBundleIdentifier']=='org.localtest.orchideditor.appkitshim' and
        info['MinimumOSVersion']=='18.0' and int(info['CFBundleVersion'])>=24 and
        info['CFBundleSupportedPlatforms']==['iPhoneSimulator' if simulator else 'iPhoneOS'],'unexpected framework identity')
    dest=Path('work')/sdk/'Payload/MacProbe.app/Frameworks/AppKitShim.framework'
    for rel,data in members.items():
        p=dest/rel
        p.parent.mkdir(parents=True,exist_ok=True)
        with p.open('xb') as f:f.write(data)
    binary=dest/'AppKitShim'
    binary.chmod(0o755)
    return binary,dict(archive=expected,framework=digest(binary),build=info['CFBundleVersion'])

def test():
    require(os.getenv('RUNNER_ENVIRONMENT')=='github-hosted' and cli('uname','-m')=='arm64','fresh Mac only')
    run=os.environ['EDITOR_RUN']
    require(run.isdigit(),'expected editor run')
    os.environ['ORCHID_MAIN_NAMES']='1'
    os.environ['ORCHID_RELEASE_BRIDGE']='1'
    app=newest()
    os.environ['DEVELOPER_DIR']=str(app/'Contents/Developer')
    from loader import imports,analyze
    WORK.mkdir(parents=True)
    version=app_version(app)
    print('BRIDGE_HOST',version,cli('xcodebuild','-version',timeout=210),flush=True)
    report=dict(run=run,version=version,packages={},sdk={},results={})
    def save():(OUT/'bindings.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    for sdk,file,env in [('iphoneos','work/device/Orchid-resign.ipa','IPA_DIGEST'),('iphonesimulator','work/simulator-only.tar','TAR_DIGEST')]:
        image,origin=extract(sdk,Path(file),os.environ[env])
        cli('codesign','--verify','--strict',image.parent,timeout=145)
        symbols=cli('xcrun','nm','-gUj',image,timeout=140).splitlines()
        require(len(symbols)>60,'incomplete editor framework')
        (OUT/(sdk+'-exports.txt')).write_text('\n'.join(sorted(symbols))+'\n')
        report['sdk'][sdk]=cli('xcrun','--sdk',sdk,'--show-sdk-version')
        report['packages'][sdk]=origin
        print('SIGNED_EDITOR_SHIM',sdk,origin['build'],origin['framework'],len(symbols),flush=True)
        save()
    root=app/'Contents'
    main=root/'MacOS/Xcode'
    kit=root/'Frameworks/IDEKit.framework/IDEKit'
    before=[digest(p) for p in [main,kit]]
    analyze(app)
    graph=OUT/f'loader-{version}.json'
    report['graph']=digest(graph)
    results=json.loads(graph.read_bytes())
    records=imports(cli('xcrun','nm','-arch','arm64','-um',main,timeout=130))
    require(len(records)>20 and len({s for _,s,_ in records})==len(records),'unexpected direct imports')
    report['launcher']=[dict(provider=owner,name=name,weak=weak) for owner,name,weak in sorted(records)]
    report['imports']={'Xcode':needed(main),'IDEKit':needed(kit)}
    symbols=set(results['appkitRequired'])
    if os.environ.get('ORCHID_GUI_REFERENCE')=='1':
        from active_link import compare
        groups,report['activity']=compare(app,Path('work/activity/activity.json'))
        require(symbols<=groups['GUI-Build-AppKit'],'different direct symbols')
        symbols.update(groups['GUI-Build-AppKit'])
    names=sorted(symbols|{n for owner,n,weak in records if not weak})
    require(all(SYMBOL.fullmatch(s) for s in names),'unknown spellings')
    report['before']=before
    report['after']=[digest(p) for p in [main,kit]]
    require(before==report['after'],'stock image changed')
    report['names']=names
    save()
    for sdk in ['iphoneos','iphonesimulator']:
        cli(*flags(sdk,False)[:6],'-fobjc-arc','-c','host/LinkPanel.m','-o',WORK/(sdk+'-app.o'),timeout=150)
        report['results'][sdk]={}
        for flag,bridge in [('system',False),('editor',True)]:
            for n,bad in [('_NSLog',False),('_OrchidAbsentControl',True),('_OBJC_CLASS_$_IDEApplication',True)]:
                missing,_=probe([n],sdk,bridge)
                require(missing==([n] if bad else []),'unexpected isolated link '+n)
            print('BRIDGE_CONTROLS',sdk,flag,'NSLog=1 missing=0 principal=0',flush=True)
            r=resolve(names,sdk,bridge)
            report['results'][sdk][flag]=r
            print('BRIDGE_LINK',sdk,flag,len(names),len(r['bound']),len(r['unresolved']),r['passes'],flush=True)
            save()
    report['panel']=interactive(report['results']['iphonesimulator']['editor']['bound'])
    save()
    print('RELEASE_BIND_PASS',version,len(report['panel']['observed']),flush=True)

if __name__=='__main__':test()
