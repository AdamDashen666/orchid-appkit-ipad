"""Build open-source Swift Build components against the selected system SDKs.
All products are our test programs, linked from the monitored sources.
No Apple IDE bundle contents are written to the evidence directory.
"""
from pathlib import Path
import hashlib, json, shutil, subprocess, os, sys
sys.path.insert(0,str(Path('host').resolve()))
from install import cli,run,create,require
from sdk_types import newest,app_version

rev='a7e946cbf4ce7f11b21f748d20402eb81e61f962'
work=Path('work').resolve()
out=Path('out').resolve()
source=Path('native/swbuild').resolve()
sample=work/'Probe'
swift=work/'swift-build'
markers={'ProjectTest':'SWBUILD_MODEL_PASS','ServiceTest':'SWBUILD_SERVICE_PASS'}

def call(log,args,timeout=1200):
    file=out/(log+'.log')
    print('START',log,flush=True)
    with file.open('wb') as f:
        try:p=subprocess.run(args,stdout=f,stderr=subprocess.STDOUT,cwd=sample,timeout=timeout)
        except subprocess.TimeoutExpired:
            print('TIMEOUT',log);return 124
    rows=file.read_text(errors='replace').splitlines()
    print('\n'.join([x[:300] for x in rows if 'error:' in x][:8]+[s[:300] for s in rows[-6:]]),flush=True)
    print('RESULT',log,p.returncode,flush=True)
    return p.returncode

def prepare():
    require(cli('uname','-m')=='arm64','ARM64 Mac only')
    latest=newest()
    os.environ['DEVELOPER_DIR']=str(latest/'Contents/Developer')
    environment='\n'.join([cli('sw_vers'),cli('xcodebuild','-version'),cli('xcrun','swift','--version'),rev])
    print(environment)
    (out/'host.txt').write_text(environment+'\n')
    sample.mkdir(parents=True)
    cli('git','init','-q',swift)
    cli('git','-C',swift,'fetch','--depth','1','--no-tags','https://github.com/swiftlang/swift-build.git',rev,timeout=300)
    cli('git','-C',swift,'checkout','--detach','-q','FETCH_HEAD')
    require(cli('git','-C',swift,'rev-parse','HEAD')==rev,'source revision mismatch')
    shutil.copyfile(source/'Package.swift',sample/'Package.swift')
    for n,d in [('ProjectTest','Model'),('ServiceTest','Service'),('PlanTest','Plan'),('OrchidBuild','App')]:
        (sample/d).mkdir()
        shutil.copyfile(source/(n+'.swift'),sample/d/(n+'.swift'))
    if os.getenv('ORCHID_SWB_SCOPE','').startswith('forge'):
        from forge_build import configure
        configure(source,sample)
    if os.getenv('ORCHID_SWB_SCOPE')=='studio':
        from studio_build import configure
        configure(source,sample)
    for d in ['Plan','App']:
        for item in ['Workbench.swift','ClientPhases.swift']:
            shutil.copyfile(source/item,sample/d/item)
    if (source/'Package.resolved').is_file():shutil.copyfile(source/'Package.resolved',sample/'Package.resolved')
    status=call('resolve',['xcrun','swift','package','resolve'],540)
    if status:status=call('resolve-retry',['xcrun','swift','package','resolve'],540)
    require(status==0,'could not resolve SwiftPM input')
    lock=sample/'Package.resolved'
    if (source/'Package.resolved').is_file():
        require(json.loads(lock.read_bytes())['pins']==json.loads((source/'Package.resolved').read_bytes())['pins'],'dependency versions changed')
    shutil.copyfile(lock,out/'Package.resolved')
    print('PROJECT_RESOLVED',len(json.loads(lock.read_bytes())['pins']))

def build_flags(tag):
    sdk,target={'sim':('iphonesimulator','arm64-apple-ios18.0-simulator'),'device':('iphoneos','arm64-apple-ios18.0'),
                'mac':('macosx','arm64-apple-macos15.0')}[tag]
    path=cli('xcrun','--sdk',sdk,'--show-sdk-path',timeout=160)
    flags=['xcrun','swift','build','--disable-automatic-resolution','-j','3','--triple',target,'--sdk',path,
           '-Xswiftc','-gnone','-Xcc','-g0','-Xcxx','-g0']
    if tag!='mac':
        # Keep the host manifest separate from the two cross-compilation jobs.
        os.environ.pop('SDKROOT',None)
        backend=os.environ.get('ORCHID_SWB_BACKEND','native-root')
        require(backend in ['native-root','driver'],'unknown backend')
        if backend=='native-root':
            flags.extend(['--build-system','native','-Xlinker','-syslibroot','-Xlinker',path])
        flags.extend(['-Xswiftc','-Xclang-linker','-Xswiftc','-isysroot','-Xswiftc','-Xclang-linker','-Xswiftc',path])
    return flags

def build(tag,product):
    flags=build_flags(tag)
    if os.getenv('ORCHID_SWB_SCOPE','').startswith('client-'):
        flags.extend(['-Xswiftc','-DORCHID_CLIENT'])
    if product=='OrchidForge':
        flags.extend(['-Xswiftc','-DORCHID_FORGE'])
    if product in ('OrchidBuild','OrchidForge'):
        flags.extend(['-Xlinker','-rpath','-Xlinker','@executable_path/Frameworks'])
    step=tag+'-'+product
    status=call(step,flags+['--product',product],1700)
    if status:return None
    binary=Path(subprocess.check_output(flags+['--show-bin-path'],cwd=sample,text=True).strip())/product
    require(binary.is_file(),'missing executable')
    if product in ('PlanTest','OrchidBuild'):
        for folder in sorted(binary.parent.glob('*.bundle')):
            print('SWB_RESOURCE',folder.name,len(list(folder.rglob('*.xcspec'))))
    cli('codesign','--force','-s','-',binary)
    cli('codesign','--verify','--strict',binary)
    info=cli('xcrun','vtool','-show-build',binary)+'\n'+cli('xcrun','otool','-L',binary)
    (out/(step+'.txt')).write_text(info.replace(str(work),'<work>')+'\n')
    if tag!='mac' and product in ('OrchidForge','OrchidBuild'):
        from compare_sdk import product_info
        sdk='iphoneos' if tag=='device' else 'iphonesimulator'
        version=cli('xcrun','--sdk',sdk,'--show-sdk-version',timeout=150)
        meta=product_info(binary.read_bytes(),'IOS' if tag=='device' else 'IOSSIMULATOR',version)
        print('SWB_PRODUCT_SDK',step,meta['platform'],meta['sdkVersion'],flush=True)
    print('SWBUILD_PRODUCT',step,binary.stat().st_size,hashlib.sha256(binary.read_bytes()).hexdigest())
    return binary

def main():
    for directory in [out,work]:directory.mkdir(exist_ok=True)
    prepare()
    mode=os.getenv('ORCHID_SWB_SCOPE','sim')
    if mode in ('forge','forge-sim','forge-device'):
        from forge_build import pack
        pack(mode,build,rev,source,swift,sample,out,work)
        return
    if mode in ('app','app-sim','app-device'):
        from app_build import pack
        pack(mode,build,rev,source,swift,sample,out,work)
        return
    require(mode in ['sim','device','mac','model','plan-sim','plan-mac','plan-device','client-mac','client-sim'],'unknown Swift Build scope')
    tag='sim' if mode=='model' else mode.split('-')[-1]
    if mode.startswith(('plan-','client-')):
        markers.clear()
        markers['PlanTest']='SWB_PLAN_PASS'
    observations={}
    device=None
    try:
        for product in markers:
            binary=build(tag,product)
            observations[product]={'built':binary is not None}
            if binary and tag!='device':
                if tag=='sim' and not device:
                    device,spec=create()
                    cli('xcrun','simctl','bootstatus',device,'-b',timeout=480)
                    (out/'selected.json').write_text(json.dumps(spec,indent=2))
                name='invoke-'+tag+'-'+product
                args=(['xcrun','simctl','spawn',device] if device else [])+[binary]
                status=call(name,args,180)
                observations[product]['executed']=status==0 and markers[product]+' '+tag+' ' in (out/(name+'.log')).read_text(errors='replace')
            (out/'result.json').write_text(json.dumps(observations,indent=2)+'\n')
            if mode=='model':break
        require(all(v['built'] and (tag=='device' or v['executed']) for v in observations.values()),'review component results')
        print('SWBUILD_VALIDATED',mode,flush=True)
    finally:
        if device:
            run('xcrun','simctl','shutdown',device)
            run('xcrun','simctl','delete',device)
if __name__=='__main__':main()
