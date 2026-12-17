"""Isolate the effect of module cache, input and object destination paths.
Run in the source directory after native/windows.ps1. Does not sign for a device.
"""
import argparse,json,os,re,subprocess,sys,tempfile,zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'editor'))
from object_paths import section,compare_pair,sha,require

PLANS=[('base','A','A','A'),('input','B','A','A'),('cache','A','B','A'),
       ('output','A','A','B'),('all','B','B','B'),('repeat','A','A','A')]

def control(root,platform,name):
    file=root/platform/(name+'Swift'+('.sim.zip' if platform=='sim' else '-lld.ipa'))
    with zipfile.ZipFile(file) as z:return z.read('Payload/'+name+'.app/'+name)

def build(controls,dest,folder,bin_dir,lld,modules):
    require(os.name=='nt' and ROOT.samefile(Path.cwd()),'use Windows in the source directory')
    swift=bin_dir/'swift-frontend.exe'
    clang=bin_dir/'clang.exe'
    result={'tools':{p.name:sha(p.read_bytes()) for p in [swift,clang,lld]},'records':[]}
    def run(*args,cwd=ROOT):
        subprocess.run(list(map(str,args)),check=True,timeout=240,cwd=cwd,stdout=subprocess.DEVNULL)
    for kind in ('device','sim'):
        sim=kind=='sim'
        sdk='iphonesimulator' if sim else 'iphoneos'
        platform='ios-simulator' if sim else 'ios'
        triple='arm64-apple-ios17.0'+('-simulator' if sim else '')
        base=folder/kind
        run(sys.executable,'-B','native/windows_build.py','--dest',base,'--modules',modules,
            '--swift',swift,'--clang',clang,'--lld',lld,*(['--simulator'] if sim else []))
        for name in ('Orchard','Pulse'):
            expected=control(controls,kind,name)
            require(control(folder,kind,name)==expected,'base build differs')
            files=[ROOT/'native/ScoreStandard.swift'] if name=='Orchard' else sorted((ROOT/'native/Pulse').rglob('*.swift'))
            units=['WindowInteractive'] if name=='Orchard' else ['Controls','Progress']
            case=base/(name+'Swift')
            test=base/(name+'-controls')
            for sub in ('A','B'):
                here=test/sub
                here.mkdir(parents=True)
                for f in files:(here/f.name).write_bytes(f.read_bytes())
            for experiment,src,cache,out in PLANS:
                path=test/out/'Swift.o'
                run(swift,'-c','-target',triple,'-module-name','OrchidApp','-O','-resource-dir',modules,
                    '-module-cache-path',test/cache/'cache','-no-color-diagnostics','-parse-as-library','-o',path,
                    *(test/src/f.name for f in files))
                obj=path.read_bytes()
                label='-'.join([name,kind,experiment])
                target=test/('Link-'+experiment)
                target.mkdir()
                run(lld,'-flavor','darwin','-arch','arm64','-platform_version',platform,'17.0','17.0',path,
                    *(case/(f+'.o') for f in units),'-L'+str(base/'Declarations'/kind),'-L'+str(modules/sdk),
                    '-lswiftCore','-lSystem','-lobjc','-lFoundation','-lCoreFoundation','-lUIKit','-o',name,'-adhoc_codesign',cwd=target)
                binary=(target/name).read_bytes()
                require(binary==expected and str(folder).encode() not in obj and
                        folder.as_posix().encode() not in obj,'different linked product or leaked path')
                result['records'].append(dict(label=label,control=experiment,sha=sha(obj),binary=sha(binary),
                                              segment=section(obj,kind)))
                if not (dest/(sha(obj)+'.o')).exists():(dest/(sha(obj)+'.o')).write_bytes(obj)
    (dest/'observations.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n',encoding='utf8')

def verify(controls,dest):
    result=json.loads((dest/'observations.json').read_bytes())
    require(set(result['tools'])=={'swift-frontend.exe','clang.exe','rust-lld.exe'} and
            all(re.fullmatch('[a-f0-9]{64}',v) for v in result['tools'].values()),'tool identity')
    records=result['records']
    require(len(records)==24,'missing controlled compilation')
    for kind in ('device','sim'):
        for name in ('Orchard','Pulse'):
            signed=control(controls,kind,name)
            digest=sha(signed)
            data={}
            for experiment,src,cache,out in PLANS:
                label='-'.join([name,kind,experiment])
                item,=[v for v in records if v['label']==label]
                require(re.fullmatch('[a-f0-9]{64}',item['sha']),'invalid object key')
                obj=(dest/(item['sha']+'.o')).read_bytes()
                require(item==dict(label=label,control=experiment,sha=sha(obj),binary=digest,segment=section(obj,kind)),
                        'invalid experiment record')
                data[experiment]=obj
            for k in ['input','cache','repeat']:
                require(data[k]==data['base'],'different object despite fixed output')
            require(data['output']==data['all'] and compare_pair(data['base'],data['output'],kind)=='module-hash-only',
                    'not isolated to destination and module hash')
            require(all(bytes.fromhex(section(o,kind)['hash']) not in signed for o in data.values()),
                    'input hash still in final executable')
            print('WINDOWS_MODULE_PAIR',name,kind,'output-only',section(data['base'],kind)['offset'],digest)
    print('OBJECT_PATH_TEST_PASS',len(records),'Swift compilations and matching Mach-O links')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('controls',type=Path,help='directory with device and sim products from windows.ps1')
    p.add_argument('dest',type=Path)
    p.add_argument('--build',type=Path,metavar='RUST_LLD',help='also run compilations, specify rust-lld.exe')
    p.add_argument('--bin',type=Path,default=ROOT/'work/bin')
    p.add_argument('--modules',type=Path,default=ROOT/'work/oss-swift')
    a=p.parse_args()
    if a.build:
        a.dest.mkdir(parents=True)
        with tempfile.TemporaryDirectory(prefix='Orchid-obj-') as root:
            build(a.controls,a.dest,Path(root).resolve(),a.bin.resolve(),a.build.resolve(),a.modules.resolve())
    verify(a.controls,a.dest)
