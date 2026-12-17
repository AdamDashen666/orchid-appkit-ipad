"""Link independent, generated references to the desktop import names. Hosted Macs only.
No desktop implementation or header is copied. No referenced function is invoked.
"""
from pathlib import Path
import json,os,plistlib,sys,re,shutil,subprocess,time,hashlib
from install import run,cli,require,create,query_container
from sdk_types import newest,app_version

OUT=Path('out')
WORK=Path('work/imports')
SYMBOL=re.compile(r'_[a-zA-Z0-9_$.]+')
def manifest(names):
    require(len(names)==len(set(names)) and all(SYMBOL.fullmatch(s) for s in names),'unsupported symbol spelling')
    lines=['extern const unsigned char ref%d __asm__("%s");'%(k,s) for k,s in enumerate(names)]
    lines+=['const unsigned orchidCount = %d;'%len(names),
            'const void *const orchidEntries[] = {'+', '.join('&ref%d'%k for k in range(len(names)))+'};',
            'const char *const orchidNames[] = {'+', '.join('"'+s+'"' for s in names)+'};']
    return '\n'.join(lines)+'\n'
def needed(image):
    raw=cli('xcrun','nm','-arch','arm64','-um',image)
    allnames,strong=set(),set()
    for line in raw.splitlines():
        m=re.search(r'(\S+) \(from AppKit\)\s*$',line)
        if m:
            allnames.add(m[1])
            if not re.search(r'\bweak\b',line[:m.start()]):strong.add(m[1])
    require(strong and all(SYMBOL.fullmatch(s) for s in allnames),'bad AppKit import list')
    return dict(all=sorted(allnames),strong=sorted(strong))
def flags(sdk,extra):
    minimum='18.0' if os.getenv('ORCHID_RELEASE_BRIDGE')=='1' else '17.0'
    triple='arm64-apple-ios'+minimum+('-simulator' if sdk=='iphonesimulator' else '')
    args=['xcrun','--sdk',sdk,'clang','-target',triple]
    if extra:args+=['-F',f'work/{sdk}/Payload/MacProbe.app/Frameworks','-framework','AppKitShim','-Wl,-rpath,@executable_path/Frameworks']
    if os.getenv('ORCHID_MAIN_NAMES')=='1':args+=['-framework','CoreFoundation','-lobjc']
    return args+['-framework','UIKit','-framework','Foundation']

def probe(names,sdk,shim,destination=None):
    test=WORK/'Reference.c'
    test.write_text(manifest(names))
    exe=destination or WORK/'trial'
    p=run(*flags(sdk,shim),test,WORK/(sdk+'-app.o'),'-o',exe,timeout=100)
    if p.returncode==0:
        require(exe.stat().st_size>2000,'linker returned no data')
        return [],''
    msg=p.stderr.replace(str(Path.cwd()),'<root>')
    require('undefined symbol' in msg.lower(),msg[-1200:])
    # New and classic Apple linkers format missing references differently.
    missing=sorted(s for s in names if ('"'+s+'"') in msg or ('undefined symbol: '+s+'\n') in msg)
    if not missing:
        # Swift and Objective-C diagnostic text may be demangled. Use the result
        # of an actual one-reference link rather than guessing from its spelling.
        if len(names)==1:
            require('referenced from:' in msg and 'orchidEntries' in msg,'failure outside the address table '+msg[:380])
            return list(names),msg
        mid=len(names)//2
        left,_=probe(names[:mid],sdk,shim)
        right,_=probe(names[mid:],sdk,shim)
        missing=left+right
        require(missing,'inconsistent bisection '+msg[:500])
    return missing,msg

def resolve(names,sdk,shim):
    remaining=set(names)
    attempts=[]
    failure=''
    while remaining:
        missing,msg=probe(sorted(remaining),sdk,shim)
        attempts.append(dict(requested=len(remaining),reportedMissing=len(missing)))
        if not missing:break
        if not failure:failure=msg
        remaining.difference_update(missing)
        require(len(attempts)<=len(names),'no link progress')
    require(remaining,'no positive links')
    # Separately verify two previously unresolved names, preventing a diagnostic
    # about a related name from being counted as evidence.
    negatives=sorted(set(names)-remaining)
    for item in negatives[:1]+negatives[-1:]:
        found,_=probe([item],sdk,shim)
        require(found==[item],'single-name control '+item)
    return dict(bound=sorted(remaining),unresolved=negatives,passes=attempts,firstError=failure[:820])

def interactive(names):
    folder=WORK/'LinkPanel.app'
    folder.mkdir()
    (folder/'Frameworks').mkdir()
    source=Path('work/iphonesimulator/Payload/MacProbe.app/Frameworks/AppKitShim.framework')
    shutil.copytree(source,folder/'Frameworks/AppKitShim.framework')
    ident='org.localtest.temporary.linkpanel'
    info=dict(CFBundleIdentifier=ident,CFBundleExecutable='LinkPanel',CFBundleName='LinkPanel',
              CFBundlePackageType='APPL',CFBundleVersion='1',CFBundleShortVersionString='1.0',UIDeviceFamily=[2],
              MinimumOSVersion='18.0' if os.getenv('ORCHID_RELEASE_BRIDGE')=='1' else '17.0',
              CFBundleSupportedPlatforms=['iPhoneSimulator'],UILaunchScreen={})
    info['UIApplicationSceneManifest']=dict(UIApplicationSupportsMultipleScenes=False,
        UISceneConfigurations=dict(UIWindowSceneSessionRoleApplication=[
            dict(UISceneConfigurationName='Default',UISceneDelegateClassName='LinkPanelScene')]))
    (folder/'Info.plist').write_bytes(plistlib.dumps(info))
    missing,msg=probe(names,'iphonesimulator',True,folder/'LinkPanel')
    require(not missing,msg[:250])
    cli('codesign','-fs','-',folder)
    cli('codesign','--verify','--deep','--strict',folder)
    device,spec=create()
    try:
        cli('xcrun','simctl','bootstatus',device,'-b',timeout=410)
        cli('xcrun','simctl','install',device,folder,timeout=260)
        path=(OUT/'panel.log').resolve()
        start=time.time()
        launch=cli('xcrun','simctl','launch','--stderr='+str(path),device,ident,timeout=270)
        pid=re.search(re.escape(ident)+r':\s+([0-9]+)',launch)
        require(pid,'no panel launch response')
        print('PANEL_PID',pid[1],flush=True)
        r,_=query_container(device,ident,'data')
        require(r.returncode==0,'no simulator data container')
        data=Path(r.stdout.strip())
        require(data.is_absolute() and device.lower() in str(data).lower(),'unexpected test container')
        result=data/'Documents/providers.json'
        for _ in range(120):
            if result.is_file():break
            time.sleep(1)
        if not result.is_file():
            from stock_entry import crashes
            print('PANEL_EXIT',run('ps','-p',pid[1],'-o','comm=').returncode,flush=True)
            print('PANEL_REPORTS',crashes(folder/'LinkPanel',start),flush=True)
            run('xcrun','simctl','io',device,'screenshot','out/panel.png',timeout=160)
        require(result.is_file(),'panel failed '+(path.read_text()[:420] if path.exists() else 'no stderr'))
        providers=json.loads(result.read_bytes())
        require(sorted(providers)==names,'incorrect runtime bind set')
        time.sleep(3)
        cli('xcrun','simctl','io',device,'screenshot','out/panel.png',timeout=180)
        return dict(simulator=spec,observed=providers)
    finally:
        run('xcrun','simctl','shutdown',device)
        run('xcrun','simctl','delete',device)

def main():
    require(os.getenv('RUNNER_ENVIRONMENT')=='github-hosted','use an isolated Mac')
    WORK.mkdir(parents=True)
    current=Path(cli('xcode-select','-p')).resolve().parents[1]
    apps=list(dict.fromkeys([current,newest()]))
    whole=os.getenv('ORCHID_MAIN_NAMES')=='1'
    report={'handles':{},'results':{},'sdk':{}}
    if whole:report['direct']={}
    def save(): (OUT/'link-study.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    for host in apps:
        root=host/'Contents'
        sample={key:needed(root/name) for key,name in [('main','MacOS/Xcode'),('IDEKit','Frameworks/IDEKit.framework/IDEKit')]}
        report['handles'][app_version(host)]=sample
        if whole:
            from loader import imports
            allrows=imports(cli('xcrun','nm','-arch','arm64','-um',root/'MacOS/Xcode'))
            require(len(allrows)>20 and len({s for _,s,_ in allrows})==len(allrows),'unexpected direct import list')
            require(all(SYMBOL.fullmatch(s) for _,s,_ in allrows),'unexpected symbol format')
            report['direct'][app_version(host)]=[dict(owner=k,name=s,weak=w) for k,s,w in sorted(allrows)]
    names=sorted(set.union(*(set(item['strong']) for value in report['handles'].values() for item in value.values())))
    if whole:
        names=sorted({r['name'] for item in report['direct'].values() for r in item if not r['weak']})
        print('DIRECT_IMPORT_VERSIONS',[(v,len(d)) for v,d in report['direct'].items()],flush=True)
    report['strongNames']=names
    save()
    for sdk in ('iphoneos','iphonesimulator'):
        report['sdk'][sdk]=cli('xcrun','--sdk',sdk,'--show-sdk-version')
        cmd=flags(sdk,False)[:6]
        cli(*cmd,'-fobjc-arc','-c','host/LinkPanel.m','-o',WORK/(sdk+'-app.o'))
        report['results'][sdk]={}
        for bridge in (False,True):
            require(probe(['_NSLog'],sdk,bridge)[0]==[],'baseline linkage failed')
            require(probe(['_OrchidAbsentControl'],sdk,bridge)[0]==['_OrchidAbsentControl'],'negative linkage failed')
            if whole:
                principal='_OBJC_CLASS_$_IDEApplication'
                found,_=probe([principal],sdk,bridge)
                require(found==[principal],'unexpected principal provider')
                print('PRINCIPAL_LINK_UNAVAILABLE',sdk,('bridge' if bridge else 'sdk'),flush=True)
            record=resolve(names,sdk,bridge)
            tag='bridge' if bridge else 'sdk'
            report['results'][sdk][tag]=record
            print('STRONG_LINK',sdk,tag,len(names),len(record['bound']),len(record['unresolved']),record['passes'],flush=True)
            save()
    report['panel']=interactive(report['results']['iphonesimulator']['bridge']['bound'])
    save()
    print('APPKIT_REFERENCE_BIND_PASS',len(report['panel']['observed']),flush=True)
if __name__=='__main__':main()
