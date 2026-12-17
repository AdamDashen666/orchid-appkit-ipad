"""Observe our own disposable simulator app's Swift artifacts without changing it.
Only the fixed 0.15.2 archive and the two built-in projects are accepted.
"""
from pathlib import Path
import argparse,json,platform,re,struct,subprocess,sys,tempfile,time,uuid
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from simulator_archive import cli,data,run,inspect,profile,checked_profile,check_signature,EXPECTED,HOME,APPS,require,sha,install_own
from retag import commands

# The seed uses an open Score.swift file. Compare two subsequent builds
# through the project UI for each app, keeping the seed receipts separately.
FILES=('Orchard-01','Orchard-02','Orchard-03','Pulse-01','Pulse-02')
TARGETS=('device','sim')
def load(path):return json.loads(path.read_bytes())
def collect(work,objects,observed):
    # Nothing in this directory existed before installation on the new UDID.
    # Only small MH_OBJECT records from known compiler output paths may be kept.
    active=False
    for base in work.iterdir():
        if not re.fullmatch('[0-9A-Fa-f-]{36}',base.name) or base.is_symlink():continue
        active=True
        for target in reversed(TARGETS):
            p=base/target/'Swift.o'
            try:
                info=p.stat(follow_symlinks=False)
                identity=(info.st_ino,info.st_mtime_ns,info.st_size)
                if observed.get(p)==identity or not 200<=info.st_size<=30000:continue
                if p.is_symlink() or not p.is_file() or p.resolve()!=p:continue
                with p.open('rb') as f:b=f.read(30001)
                if len(b)>30000 or b[:4]!=b'\xcf\xfa\xed\xfe' or len(b)<200 or struct.unpack_from('<I',b,12)[0]!=1:continue
                objects[(base.name,target,sha(b))]=b
                if len(b)==info.st_size:observed[p]=identity
                require(len(objects)<100,'unexpected number of object files')
            except (FileNotFoundError,NotADirectoryError):
                pass # the editor removes its own scratch directory after packaging
    return active

def observe(device,container,folder):
    scratch=container/'tmp'
    require(scratch.is_dir() and scratch.resolve()==scratch and
            not list((container/'Library/Caches').glob('Studio-*.json')),'not an empty lab container')
    subprocess.run(['ruby','editor/project.rb'],check=True)
    objects,observed={},{}
    args=['xcodebuild','test','-project','work/EditorChecks.xcodeproj','-scheme','EditorChecks',
          '-destination','platform=iOS Simulator,id='+device,'-derivedDataPath','work/Derived',
          '-parallel-testing-enabled','NO','-only-testing:OrchidUITests/EditorUI/testObjectIdentity',
          'SWIFT_ACTIVE_COMPILATION_CONDITIONS=ORCHID_CAPTURE_OBJECTS']
    with (folder/'ui.log').open('xb') as stream:
        with subprocess.Popen(args,stdout=stream,stderr=subprocess.STDOUT) as child:
            deadline=time.monotonic()+1250
            try:
                while child.poll() is None:
                    require(time.monotonic()<deadline,'UI deadline expired')
                    # The simulator object is the last to be created. The
                    # compiler can finish linking and erase it within 25 ms.
                    active=collect(scratch,objects,observed)
                    time.sleep(.0008 if active else .005)
            finally:
                if child.poll() is None:child.terminate()
    print('OBJECT_CAPTURE',child.returncode,len(objects),flush=True)
    reports=[]
    for item in (container/'Library/Caches').glob('Studio-*.json'):
        require(re.fullmatch('Studio-[A-Fa-f0-9-]{36}.json',item.name) and item.resolve()==item and
                item.stat().st_size<16384,'unexpected event report')
        reports.append((load(item),item.stem[len('Studio-'):]))
    reports.sort(key=lambda x:x[0]['time'])
    (folder/'transactions.json').write_text(json.dumps([r for r,_ in reports],sort_keys=True,indent=2)+'\n')
    require(child.returncode==0 and len(reports)==len(FILES),'seed or four project builds were not completed')
    missing=[]
    for i,(row,compile_id) in enumerate(reports):
        name=FILES[i]
        product=name.split('-')[0]
        require(product==row['product'] and row['completed'] is True,'build failed')
        for kind in TARGETS:
            record,=[e for e in row['events'] if e.startswith('STUDIO_ARTIFACT '+kind+'/Swift.o ')]
            _,_,size,digest=record.split()
            obj=objects.get((compile_id,kind,digest))
            print('OBJECT_ARTIFACT',i,kind,size,digest,'found',obj is not None,flush=True)
            if not obj:
                if i>0:missing.append((i,kind))
            else:
                require(len(obj)==int(size),'unexpected Swift.o size')
                require(b'/Users/' not in obj and b'/private/' not in obj,'unexpected local file name')
                (folder/(name+'-'+kind+'.o')).write_bytes(obj)
            archive=name+('.ipa' if kind=='device' else '.sim.zip')
            source=container/'Documents'/archive
            require(source.is_file() and source.resolve()==source and 1000<source.stat().st_size<300000,'bad export')
            (folder/archive).write_bytes(source.read_bytes())
    require(not missing,'Swift.o not observed during builds '+str(missing))
    cli('xcrun','simctl','io',device,'screenshot',folder/'four-builds.png',timeout=90)

def capture(archive,folder,runtime):
    require(sys.platform=='darwin' and platform.machine()=='arm64','requires an Apple Silicon Mac')
    folder.mkdir(exist_ok=True)
    require(not (folder/'ui.log').exists() and not (folder/'source.json').exists(),'choose a new directory')
    chosen=profile(data('devicetypes'),data('runtimes'),runtime,'11')
    with tempfile.TemporaryDirectory(prefix='orchid-objects-') as d:
        root=Path(d).resolve()
        images,_=inspect(archive,root)
        app=root/HOME
        state=dict(**chosen,tar=EXPECTED,binaries=images,disposed=False)
        check_signature(app)
        target=cli('xcrun','simctl','create','Orchid objects '+uuid.uuid4().hex,
                   chosen['deviceType'],chosen['runtimeID'],timeout=200)
        device=str(uuid.UUID(target)).upper()
        try:
            cli('xcrun','simctl','bootstatus',device,'-b',timeout=560)
            install_own(device,app)
            code=APPS['Orchid'][1]
            container=Path(cli('xcrun','simctl','get_app_container',device,code,'data',timeout=140)).resolve()
            require(container.is_dir() and device.lower() in str(container).lower() and
                    container.parent.name=='Application' and str(uuid.UUID(container.name))==container.name.lower(),
                    'unknown app container')
            observe(device,container,folder)
        finally:
            run('xcrun','simctl','shutdown',device,timeout=150)
            cli('xcrun','simctl','delete',device,timeout=180)
            state['disposed']=True
            (folder/'source.json').write_text(json.dumps(state,indent=2,sort_keys=True)+'\n')

def section(blob,kind):
    require(struct.unpack_from('<IIII',blob,0)[:2]==(0xfeedfacf,0x100000c) and
            struct.unpack_from('<I',blob,12)[0]==1,'not an ARM64 object')
    tags=[]
    sections={}
    for cmd,pos,size in commands(blob):
        if cmd==0x32:tags.append(struct.unpack_from('<I',blob,pos+8)[0])
        if cmd!=0x19:continue
        count=struct.unpack_from('<I',blob,pos+64)[0]
        require(size==72+count*80,'bad segment length')
        for n in range(count):
            digit=pos+72+80*n
            name=blob[digit:digit+16].split(b'\0')[0]
            if name not in (b'__swift_modhash',b'__text'):continue
            length,start=struct.unpack_from('<QI',blob,digit+40)
            require(start>32 and 0<length<=len(blob)-start and name not in sections,'bad Swift object section')
            sections[name]=(start,length)
    require(tags==[2 if kind=='device' else 7],'target mismatch')
    start,size=sections[b'__swift_modhash']
    code,n=sections[b'__text']
    require(size==16 and (start>=code+n or code>=start+size),'malformed module hash')
    return dict(offset=start,hash=blob[start:start+16].hex(),text=sha(blob[code:code+n]),bytes=n,
                without=sha(blob[:start]+b'\0'*16+blob[start+16:]))

def compare_pair(a,b,kind):
    x=section(a,kind)
    y=section(b,kind)
    if a==b:return 'identical'
    if x['without']==y['without'] and x['hash']!=y['hash'] and x['text']==y['text'] and x['offset']==y['offset']:
        start=x['offset']
        require(a[:start]==b[:start] and a[start+16:]==b[start+16:],'object comparison mismatch')
        return 'module-hash-only'
    return 'same-text' if x['text']==y['text'] else 'different-code'

def verify(folder,editor=None):
    record=load(folder/'source.json')
    checked_profile(record)
    require(record['tar']==EXPECTED and record['disposed'] is True,'archive or cleanup differs')
    if editor:
        hashes={name:h for h,name in [line.split('  ',1)for line in (editor/'simulator-sha256.txt').read_text().splitlines()]}
        require(hashes==record['binaries'],'different editor archive')
        log=(folder/'objects.log').read_text(encoding='utf8')
        require('INSTALL_OWN_CONFIRMED org.localtest.orchideditor 4 '+hashes[HOME+'/Orchid'] in log
                and log.count('OBJECT_ARTIFACT ')==2*len(FILES),'no installation or capture confirmation')
    ui=(folder/'ui.log').read_text(encoding='utf8')
    require(ui.count('ORCHID_OBJECT_FOUR_PASS')==1 and ui.count('ORCHID_OBJECT_SEED_PASS')==1 and
            'Executed 1 test, with 0 failures' in ui
            and ('** TEST SUCCEEDED **' in ui or '** TEST EXECUTE SUCCEEDED **' in ui),'four-build UI test')
    events=load(folder/'transactions.json')
    require(len(events)==len(FILES) and len({r['pid'] for r in events})==1 and all(type(x['pid']) is int and x['pid']>0 for x in events)
            and all(a['time']<b['time'] for a,b in zip(events,events[1:])),'wrong process or order')
    counts=[]
    for i,row in enumerate(events):
        name=FILES[i]
        product=name.split('-')[0]
        require(row['product']==product and row['completed'] is True and
                'ORCHID_OBJECT_BUILD '+name+'.ipa' in ui,'different product')
        stages=row['events']
        require(stages[-1]=='SWB_PLAN_PASS sim in-process' and
                [v.split()[1:3] for v in stages if v.startswith('STUDIO_PHASE ')]==
                [['Swift','0'],['Clang','0'],['Link','0']],'different phase order')
        for kind in TARGETS:
            suffix='.ipa' if kind=='device' else '.sim.zip'
            path=folder/(name+'-'+kind+'.o')
            curr=path.read_bytes() if i>0 or path.exists() else None
            result=(folder/(name+suffix)).read_bytes()
            if editor:
                receipt,=[r for r in stages if r.startswith('STUDIO_ARTIFACT '+kind+'/Swift.o ')]
                fields=receipt.split()
                require(log.splitlines().count(' '.join(['OBJECT_ARTIFACT',str(i),kind,*fields[2:],'found',str(bool(curr))]))==1,
                        'capture log disagrees with receipts')
            for leaf,buf in [('Swift.o',curr),('Result.ipa',result)]:
                if buf is None and i==0:continue
                line='STUDIO_ARTIFACT '+kind+'/'+leaf+' '+str(len(buf))+' '+sha(buf)
                require(stages.count(line)==1,'different bytes from reported phase')
            if curr:section(curr,kind)
            if editor:
                require(result==(editor/(product+'-01'+suffix)).read_bytes(),'earlier release export differs')
            if i in (2,4):
                first=(folder/(FILES[i-1]+'-'+kind+'.o')).read_bytes()
                require((folder/(FILES[i-1]+suffix)).read_bytes()==result,'second export differs')
                how=compare_pair(first,curr,kind)
                counts.append(how)
                print('OBJECT_PAIR',product,kind,how,'offset',section(curr,kind)['offset'],
                      'code',section(curr,kind)['bytes'],'archive',sha(result))
    require(len(counts)==4,'missing project comparisons')
    print('OBJECT_REPLAY_PASS',len(counts),'pairs',counts.count('module-hash-only'),'module hash only')
    return counts

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--capture',type=Path,help='fixed simulator archive, requires a clean project checkout')
    p.add_argument('--runtime',default='26.2',choices=('26.2','26.5','27.2'))
    p.add_argument('--editor',type=Path)
    args=p.parse_args()
    directory=args.folder.resolve()
    if args.capture:capture(args.capture.resolve(),directory,args.runtime)
    verify(directory,args.editor)
