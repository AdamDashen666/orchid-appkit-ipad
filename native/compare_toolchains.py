"""Use the same Swift object to compare Clang driver/cc1 and two real Mach-O linkers.
The offline review needs only the supplied records. No executable is patched.
"""
from pathlib import Path
import argparse,csv,hashlib,json,os,struct,subprocess,sys,tempfile,zipfile
from check_export import text_section,require
from check_ipa import parse_signature,signature_slots
from retag import commands
from editor_hashes import HASHES
from windows_editor import cc1
from windows_linker import BINARY
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'editor'))
from object_paths import compare_pair,section,sha

def read(path):return json.loads(path.read_bytes())
def write(path,data):
    with path.open('xb') as f:f.write(data)
def sources(case):
    root=ROOT/'native'
    if case=='PulseSwift':
        return sorted((root/'Pulse').rglob('*.swift')),[root/'Pulse/Support'/f for f in ['Controls.m','Progress.c']]
    return [root/('ScoreStandard.swift' if case=='OrchardSwift' else 'Updated.swift')],[root/'WindowInteractive.m']
def tools(ev):
    return dict(read(ev/'ModuleHash/observations.json')['tools'],**{'ld64.lld.exe':BINARY})
def make(ev,output,bin_dir,modules,lld21,lld23):
    swift=bin_dir/'swift-frontend.exe'
    clang=bin_dir/'clang.exe'
    require(os.name=='nt' and not output.exists(),'use Windows and choose a new directory')
    require({x.name:sha(x.read_bytes()) for x in (swift,clang,lld21,lld23)}==tools(ev),'compiler or linker changed')
    output.mkdir(parents=True)
    def run(*a,cwd=ROOT):
        subprocess.run([str(s) for s in a],cwd=cwd,check=True,timeout=240,stdout=subprocess.DEVNULL)
    run(sys.executable,'-B','native/stdlib.py','--check',modules)
    with tempfile.TemporaryDirectory(prefix='Orchid-link-') as temp:
        folder=Path(temp).resolve()
        sdk=folder/'declarations'
        run(sys.executable,'-B','native/layout.py',sdk,'iphonesimulator')
        for kind in ('device','sim'):
            sim=kind=='sim'
            triple='arm64-apple-ios17.0'+('-simulator' if sim else '')
            target='ios-simulator' if sim else 'ios'
            arch='iphonesimulator' if sim else 'iphoneos'
            for case in HASHES:
                swift_files,units=sources(case)
                dest=output/(kind+'-'+case)
                dest.mkdir()
                here=folder/dest.name
                here.mkdir()
                obj=here/'Swift.o'
                run(swift,'-c','-target',triple,'-module-name','OrchidApp','-O','-resource-dir',modules,
                    '-module-cache-path',here/'cache','-no-color-diagnostics','-o',obj,'-parse-as-library',*swift_files)
                write(dest/'Swift.o',obj.read_bytes())
                for mode in ['driver','cc1']:
                    compiled=[obj]
                    for i,src in enumerate(units,1):
                        item=here/f'unit-{i}.o'
                        if mode=='driver':
                            run(clang,'-target',triple,'-ffreestanding','-nostdinc','-O1','-fobjc-runtime=ios-17.0.0',
                                '-c',src,'-o',item)
                        else:run(clang,*cc1(triple,src,item))
                        compiled.append(item)
                        write(dest/(mode+'-'+item.name),item.read_bytes())
                    for key,command in [('21',[lld21]),('23',[lld23,'-flavor','darwin'])]:
                        run(*command,'-arch','arm64','-platform_version',target,'17.0','17.0','-L',sdk/kind,*compiled,
                            '-L',modules/arch,'-lswiftCore','-lSystem','-lobjc','-lFoundation','-lCoreFoundation','-lUIKit',
                            '-o','Application','-adhoc_codesign',cwd=here)
                        content=(here/'Application').read_bytes()
                        require(all(n.encode() not in content for n in (str(folder),folder.as_posix())),'temporary path in output')
                        write(dest/(mode+'-'+key+'.bin'),content)
                        print('LINK_CONTROL',dest.name,mode,key,len(content),sha(content))
    write(output/'tools.json',json.dumps(tools(ev),sort_keys=True).encode('utf8'))

def checked(blob,kind,version):
    data=list(commands(blob))
    require(struct.unpack_from('<I',blob,12)[0]==2,'not an executable')
    (pos,n),=[(i,n)for c,i,n in data if c==0x32]
    require(n==32 and struct.unpack_from('<6I',blob,pos+8)==(7 if kind=='sim' else 2,17<<16,17<<16,1,4,
                (21<<16)+262 if version=='21' else (23<<16)+261),'unexpected platform, SDK or linker')
    uuid,=[i+8 for c,i,size in data if c==0x1b and size==24]
    (start,size),=[struct.unpack_from('<II',blob,i+8) for c,i,n in data if c==0x1d and n==16]
    ent,adhoc,cms,pages=parse_signature(blob,start,size)
    slots=signature_slots(blob,start,size)
    require(not ent and adhoc and not cms and pages>1 and set(slots)=={0},'unexpected ad hoc signature')
    cd=start+struct.unpack_from('>I',blob,start+16)[0]
    off=cd+struct.unpack_from('>I',blob,cd+16)[0]
    require(blob[cd+36]==32 and blob[off:off+32]==hashlib.sha256(blob[:1<<blob[cd+39]]).digest(),'first page digest')
    return (uuid,pos+28,off)

def compare(a,b,kind):
    u,v,h=checked(a,kind,'21')
    require(checked(b,kind,'23')==(u,v,h) and len(a)==len(b) and text_section(a)==text_section(b),
            'code or layout differs between linkers')
    delta={i for i,(x,y) in enumerate(zip(a,b)) if x!=y}
    allowed=[set(range(u,u+16)),set(range(v,v+4)),set(range(h,h+32))]
    require(delta<=set.union(*allowed) and all(s&delta for s in allowed),'non-metadata difference')
    return len(delta)

def verify(ev,folder,dest):
    require(read(folder/'tools.json')==tools(ev),'different toolchain')
    receipts=read(ev/'Editor/studio-events.json')
    raw=read(ev/'Objects/transactions.json')
    stats=[]
    transcript=[]
    clang=set()
    for kind in ('device','sim'):
        sim=kind=='sim'
        records=read(ev/'NativeMatch/Windows-products'/kind/'build.json')
        for case,(stem,device,test) in HASHES.items():
            group=folder/(kind+'-'+case)
            row,=[r for r in records if r['case']==case]
            index={'OrchardSwift':0,'Updated':3,'PulseSwift':4}[case]
            events=receipts[index]['events']
            export=ev/'Editor'/(stem+('.sim.zip' if sim else '.ipa'))
            require(sha(export.read_bytes())==row['raw']==(test if sim else device),'wrong editor archive')
            with zipfile.ZipFile(export) as z:
                reference=z.read('Payload/'+row['product']+'.app/'+row['product'])
            _,units=sources(case)
            swift=(group/'Swift.o').read_bytes()
            meta=section(swift,kind)
            if case!='Updated':
                indexes=[1,2] if case=='OrchardSwift' else [3,4]
                for i in indexes:
                    obj=(ev/'Objects'/(['','Orchard-02','Orchard-03','Pulse-01','Pulse-02'][i]+'-'+kind+'.o')).read_bytes()
                    require(compare_pair(swift,obj,kind)=='module-hash-only' and
                        'STUDIO_ARTIFACT '+kind+'/Swift.o '+str(len(obj))+' '+sha(obj) in raw[i]['events'],'different Swift object')
            for i,src in enumerate(units,1):
                name='unit-'+str(i)+'.o'
                driver=(group/('driver-'+name)).read_bytes()
                frontend=(group/('cc1-'+name)).read_bytes()
                for blob in [driver,frontend]:
                    require(struct.unpack_from('<I',blob,12)[0]==1 and
                        [struct.unpack_from('<I',blob,k+8)[0] for c,k,_ in commands(blob) if c==0x32]==[7 if sim else 2],
                        'wrong object platform')
                require(driver!=frontend and sha(frontend)==row['clang'][src.stem+'.o'],'different frontend record')
                require('STUDIO_ARTIFACT '+kind+'/'+name+' '+str(len(frontend))+' '+sha(frontend) in events,
                        'different Clang receipt')
                clang.add((kind,src.name,sha(frontend)))
            for mode in ('cc1','driver'):
                a,b=[(group/(mode+'-'+version+'.bin')).read_bytes() for version in ['21','23']]
                changes=compare(a,b,kind)
                for version,image in [('21',a),('23',b)]:
                    transcript.append(' '.join(['LINK_CONTROL',group.name,mode,version,str(len(image)),sha(image)]))
                require((a==reference)==(mode=='cc1') and b!=reference and
                    (text_section(a)==text_section(reference))==(mode=='cc1'),'unexpected output comparison')
                stats.append(dict(target=kind,case=case,clang=mode,swiftText=meta['text'],LLD21=sha(a),LLD23=sha(b),
                                  editor=sha(reference),differences=changes,codeMatchesOtherLinker=True,
                                  codeMatchesEditor=text_section(a)==text_section(reference),
                                  rawMatchesEditor21=a==reference,rawMatchesEditor23=b==reference))
    require(len(stats)==12 and len(clang)==6,'missing comparator')
    if folder.resolve()==(ev/'NativeMatch/Controls').resolve():
        for iteration in [1,2]:
            lines=(folder.parent/f'links-{iteration}.log').read_text(encoding='utf8').splitlines()
            require(sorted(r for r in lines if r.startswith('LINK_CONTROL '))==sorted(transcript),
                    'stored linker transcript differs')
    with dest.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=stats[0])
        w.writeheader()
        w.writerows(stats)
    print('MATCHED_COMPILATIONS',len(clang),'Clang objects, 8 Swift pairs,',len(stats)*2,'links,',
          sum(r['rawMatchesEditor21'] for r in stats),'editor binaries reproduced.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('evidence',type=Path)
    p.add_argument('csv',type=Path)
    p.add_argument('--make',type=Path,help='build controls in a new directory on Windows')
    p.add_argument('--bin',type=Path,default=ROOT/'work/bin')
    p.add_argument('--modules',type=Path,default=ROOT/'work/oss-swift')
    p.add_argument('--llvm',type=Path,default=ROOT/'work/llvm-21/ld64.lld.exe')
    p.add_argument('--rust',type=Path,help='rust-lld.exe from 1.100.1 for the independent comparison')
    args=p.parse_args()
    if args.make:
        if not args.rust:p.error('supply --rust with --make')
        make(args.evidence,args.make.resolve(),args.bin.resolve(),args.modules.resolve(),args.llvm.resolve(),args.rust.resolve())
    verify(args.evidence,args.make or args.evidence/'NativeMatch/Controls',args.csv)
