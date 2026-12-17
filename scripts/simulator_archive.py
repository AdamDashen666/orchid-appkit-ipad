"""Offline inspection of either frozen 0.15.2 or 0.15.3 simulator archive.
Only --smoke creates a simulator. It never selects a previously existing device.
The reference programs are Mac-built controls, not projects exported by the editor.
"""
import argparse,hashlib,json,platform,plistlib,re,struct,sys,tarfile,tempfile,time,uuid
from pathlib import Path
from retag import commands
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'host'))
from install import cli,data,digest,require,run
from install_test import install_own

EXPECTED='03c4d15ab622697fe15b1ffc8c57869626fbfd8cfd9b3a06c254f9f8d19dd7b7'
REVISED='8f9b91888173b336dd456449bfb7b901086fa8dea90479a974aa7f2528ed7ed1'
VERSIONS={EXPECTED:('26','0.15.2'),REVISED:('27','0.15.3')}
SIZE=378294784
HOME='work/iphonesimulator/Payload/Orchid.app'
APPS={
    'Orchid':(HOME,'org.localtest.orchideditor','ORCHID READY'),
    'Orchard':('work/OrchardDerived/Build/Products/Release-iphonesimulator/Orchard.app',
               'org.localtest.orchardreference','ORCHID_CHILD_READY score=42'),
    'Pulse':('work/PulseDerived/Build/Products/Release-iphonesimulator/Pulse.app',
             'org.localtest.pulsereference','PULSE_CHILD_READY')}
BINARIES={p+'/'+k for k,(p,_,_) in APPS.items()}|{
    HOME+'/Frameworks/'+n+'.framework/'+n for n in ('AppKitShim','OrcCC','OrchidPlan')}

def sha(data):return hashlib.sha256(data).hexdigest()

def member_ok(item):
    name=item.name
    require((item.isfile() or item.isdir()) and name and len(name)<200 and
            not set(name.split('/')) & {'','.','..'} and not any(ch in name for ch in '\\:\0\n\r'),
            'unsafe path or member type')
    require(name in ['out/native-output.txt','out/simulator-sha256.txt'] or
            any(name==app or name.startswith(app+'/') for app,_,_ in APPS.values()),'unexpected file root')

def inspect_archive(archive,unpack=None):
    require(archive.is_file() and not archive.is_symlink() and archive.stat().st_size==SIZE,'wrong input size or file')
    with archive.open('rb') as source:
        h=hashlib.sha256()
        for chunk in iter(lambda:source.read(2**20),b''):h.update(chunk)
        identifier=h.hexdigest()
        require(identifier in VERSIONS,'unknown simulator archive digest')
        source.seek(0)
        with tarfile.open(fileobj=source,mode='r:') as stream:
            entries=stream.getmembers()
            require(len(entries)==456 and len({p.name.casefold() for p in entries})==len(entries)
                    and sum(p.isfile() for p in entries)==377 and sum(p.size for p in entries)<SIZE,'wrong archive inventory')
            for item in entries:member_ok(item)
            observed={}
            rules={}
            for item in entries:
                if item.isdir():continue
                with stream.extractfile(item) as f:b=f.read()
                require(len(b)==item.size,'short member')
                name=item.name
                if name.endswith('.app/Info.plist'):
                    info=plistlib.loads(b)
                    app=info['CFBundleExecutable']
                    prefix,package,_=APPS[app]
                    require(name==prefix+'/Info.plist' and info['CFBundleIdentifier']==package and
                            info['CFBundleSupportedPlatforms']==['iPhoneSimulator'],'wrong app')
                    if app=='Orchid':
                        require((info['CFBundleVersion'],info['CFBundleShortVersionString'])==VERSIONS[identifier],'wrong release')
                if b[:4]==b'\xcf\xfa\xed\xfe':
                    require(name in BINARIES and (item.mode & 0o111),'unexpected executable')
                    tags=[struct.unpack_from('<III',b,pos+8)for cmd,pos,size in commands(b)if cmd==0x32]
                    require(len(tags)==1 and tags[0][0]==7,'not a simulator executable')
                    observed[name]=sha(b)
                if name.endswith('.xcspec'):
                    require(name.startswith(HOME+'/'),'unexpected rule')
                    rules[name[len(HOME)+1:]]=sha(b)
                if name=='out/simulator-sha256.txt':
                    rows=[s.split('  ',1) for s in b.decode('utf8').splitlines()]
                    require(len(rows)==6,'wrong hash list')
                    declared={path:h for h,path in rows}
                if unpack:
                    target=unpack/name
                    require(unpack in target.resolve().parents,'invalid destination')
                    target.parent.mkdir(parents=True,exist_ok=True)
                    with target.open('xb') as f:f.write(b)
                    target.chmod(0o755 if name in BINARIES else 0o644)
            require(declared==observed and set(observed)==BINARIES,'executable inventory differs')
            require(len(rules)==132,'missing build rules')
            print('SIMULATOR_ARCHIVE_PASS',identifier,'6 executable images, 132 rules, 3 simulator apps',flush=True)
            return observed,rules,identifier

def inspect(archive,unpack=None):
    return inspect_archive(archive,unpack)[:2]

def profile(devices,runtimes,runtime,inches):
    # Display names can be shared by multiple memory configurations.
    # Select the exact model identifier recorded by this release's tests.
    name='iPad Pro '+inches+'-inch (M4)'
    model='com.apple.CoreSimulator.SimDeviceType.iPad-Pro-'+inches+'-inch-M4-8GB'
    system='com.apple.CoreSimulator.SimRuntime.iOS-'+runtime.replace('.','-')
    types={row['identifier'] for row in devices if row['name']==name}
    choices={row['identifier'] for row in runtimes if row['isAvailable'] and row['version']==runtime}
    print('SIMULATOR_CANDIDATES',sorted(types),sorted(choices),flush=True)
    require(model in types,'requested M4 model not installed: '+model)
    require(system in choices,'requested runtime not installed: '+system)
    return dict(model=name,runtime=runtime,deviceType=model,runtimeID=system)

def checked_profile(value):
    name=value['model']
    require(name in ('iPad Pro 11-inch (M4)','iPad Pro 13-inch (M4)') and
            value['runtime'] in ('18.5','26.2','26.5','27.2'),'bad simulator profile')
    expected=profile([dict(identifier=value['deviceType'],name=name)],
                     [dict(identifier=value['runtimeID'],version=value['runtime'],isAvailable=True)],
                     value['runtime'],name.split()[2][:2])
    require(all(value[k]==v for k,v in expected.items()),'profile mismatch')

def validate(record,images,identifier=EXPECTED):
    d=json.loads((record/'smoke.json').read_bytes())
    require(identifier in VERSIONS and d['tar']==identifier and d['binaries']==images and d['disposed'] is True,
            'different images or incomplete cleanup')
    checked_profile(d)
    require(set(d['apps'])==set(APPS),'not all apps tested')
    pids=set()
    for app,(_,bid,marker) in APPS.items():
        row=d['apps'][app]
        require(row['id']==bid and type(row['pid']) is int and row['pid']>0 and row['pid'] not in pids,'bad launch identity')
        pids.add(row['pid'])
        text=(record/(app+'.stderr')).read_text(encoding='utf-8',errors='replace')
        require(any(marker in line and (app+'['+str(row['pid'])+':') in line for line in text.splitlines()),
                'missing callback or mismatched log PID')
        image=record/(app+'.png')
        with image.open('rb') as f:require(f.read(8)==b'\x89PNG\r\n\x1a\n','invalid screenshot')
        require(image.stat().st_size>10000 and digest(image)==row['screen'],'different screenshot')
    print('SIMULATOR_APP_LAUNCH_PASS',d['model'],d['runtime'],len(pids),flush=True)

def check_signature(path):
    # Verification of the full compiler and 132 build rules can stall on
    # a busy VM. Retry only a timeout, never a rejected signature.
    for seconds in (300,480):
        t=time.monotonic()
        result=run('codesign','--verify','--deep','--strict',path,timeout=seconds)
        print('ARCHIVE_SIGNATURE_CHECK',path.name,result.returncode,round(time.monotonic()-t,2),flush=True)
        if result.returncode==0:return
        require(result.returncode==124,'strict signature verification failed: '+result.stderr[:500])
    raise RuntimeError('strict signature verification timed out twice')

def smoke(root,record,images,runtime,inches,identifier=EXPECTED):
    require(sys.platform=='darwin' and platform.machine()=='arm64','use Apple Silicon macOS with Xcode')
    require(not record.exists() and record.parent.is_dir(),'choose a new output folder')
    chosen=profile(data('devicetypes'),data('runtimes'),runtime,inches)
    for prefix,_,_ in APPS.values():check_signature(root/prefix)
    record.mkdir()
    state=dict(**chosen,binaries=images,tar=identifier,apps={},disposed=False)
    def save():
        (record/'smoke.json').write_text(json.dumps(state,indent=2,sort_keys=True)+'\n',encoding='utf8')
    save()
    tag='Orchid verified '+uuid.uuid4().hex
    target=cli('xcrun','simctl','create',tag,chosen['deviceType'],chosen['runtimeID'],timeout=180)
    target=str(uuid.UUID(target)).upper()
    try:
        cli('xcrun','simctl','bootstatus',target,'-b',timeout=540)
        for name,(prefix,bid,marker) in APPS.items():
            path=root/prefix
            install_own(target,path)
            log=record/(name+'.stderr')
            reply=cli('xcrun','simctl','launch','--stderr='+str(log),target,bid,timeout=240)
            match=re.fullmatch(re.escape(bid)+r': (\d+)',reply)
            require(match,'unrecognized launch result')
            deadline=time.monotonic()+110
            while time.monotonic()<deadline:
                if log.is_file() and marker.encode() in log.read_bytes():break
                time.sleep(0.5)
            require(log.is_file() and marker.encode() in log.read_bytes(),'no callback for '+name)
            time.sleep(3)
            image=record/(name+'.png')
            cli('xcrun','simctl','io',target,'screenshot',image,timeout=90)
            cli('xcrun','simctl','terminate',target,bid,timeout=90)
            state['apps'][name]=dict(id=bid,pid=int(match[1]),screen=digest(image))
            save()
    finally:
        # target is taken only from our successful simctl create. Never accept an external ID.
        run('xcrun','simctl','shutdown',target,timeout=120)
        cli('xcrun','simctl','delete',target,timeout=180)
        state['disposed']=True
        save()
    validate(record,images,identifier)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('archive',type=Path)
    p.add_argument('--smoke',type=Path,help='on an Apple Silicon Mac, create and dispose a new simulator and save results here')
    p.add_argument('--runtime',default='27.2',choices=('18.5','26.2','26.5','27.2'))
    p.add_argument('--inches',default='11',choices=('11','13'))
    p.add_argument('--record',type=Path,help='compare a previous smoke test to the original archive')
    args=p.parse_args()
    if args.smoke:
        with tempfile.TemporaryDirectory(prefix='Orchid-archive-') as temp:
            root=Path(temp).resolve()
            images,rules,identifier=inspect_archive(args.archive,root)
            smoke(root,args.smoke.resolve(),images,args.runtime,args.inches,identifier)
    else:images,rules,identifier=inspect_archive(args.archive)
    if args.record:validate(args.record,images,identifier)
