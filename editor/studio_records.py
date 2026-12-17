"""Check real in-process Swift Build transactions against both independent ZIP products."""
from pathlib import Path
import argparse,hashlib,json,re,zipfile,plistlib,struct,sys
def require(value,reason):
    if not value:raise ValueError(reason)
def sha(b):return hashlib.sha256(b).hexdigest()
def unique(pairs):
    require(len(pairs)==len(dict(pairs)),'duplicate key')
    return dict(pairs)
def capture(data,output):
    base=data.resolve()
    require(base.parent.name=='Application' and re.fullmatch(r'[A-Fa-f0-9-]{36}',base.name),'unexpected simulator location')
    reports=sorted((base/'Library/Caches').glob('Studio-*.json'))
    require(0<len(reports)<12,'unexpected transaction count '+str(len(reports)))
    rows=[]
    for file in reports:
        require(file.resolve()==file and file.stat().st_size<16384,'invalid evidence file')
        rows.append(json.loads(file.read_bytes(),object_pairs_hook=unique))
    rows.sort(key=lambda r:r['time'])
    (output/'studio-events.json').write_text(json.dumps(rows,indent=2,sort_keys=True)+'\n')
    for product in ['Orchard','Pulse']:
        for f in sorted((base/'Documents').glob(product+'-*')):
            if not re.fullmatch(product+r'-0[1-9]\.(ipa|sim\.zip)',f.name):continue
            require(f.resolve()==f and f.is_file() and 256<f.stat().st_size<=2**25,'unexpected export')
            (output/f.name).write_bytes(f.read_bytes())
    print('STUDIO_CAPTURED',len(rows),flush=True)
def check(folder,external=False,rows=None):
    if rows is None:rows=json.loads((folder/'studio-events.json').read_bytes(),object_pairs_hook=unique)
    stages=['Orchard-01','Orchard-02',None,'Orchard-03','Pulse-01','Orchard-04'] if not external else ['Orchard-01']
    require(isinstance(rows,list) and len(rows)==len(stages),'wrong run count')
    require(len({r['pid'] for r in rows})==1,'unexpected process boundary')
    last=0
    expected_archives=set()
    for idx,(row,export) in enumerate(zip(rows,stages),1):
        require(set(row)=={'time','pid','completed','product','paths','events'} and type(row['pid']) is int and row['pid']>0 and
                type(row['time']) in [int,float] and last<row['time']<1e10,'bad sample metadata')
        last=row['time']
        ok=export is not None
        product='Pulse' if export=='Pulse-01' else 'Orchard'
        paths=(['Sources/Support/Canvas.swift','Sources/Support/Controls.m','Sources/Support/Progress.c','Sources/Water.swift']
               if product=='Pulse' else ['Score.swift','Window.m'])
        require(row['product']==product and row['completed'] is ok and row['paths']==paths,'wrong build members')
        events=row['events']
        require(type(events)==list and all(isinstance(x,str) and 1<=len(x)<=255 and '\n' not in x for x in events),'unexpected events')
        count=2 if product=='Pulse' else 1
        seq=[r'SWB_CLOSURE sim T1,T2,T3',r'SWB_REGISTRY sim orchid orchid1\.0',
             r'SWB_OP sim description succeeded events=[1-9]\d* tasks=[1-9]\d*',
             'STUDIO_PHASE Swift '+('0' if ok else '1')+' in='+str(count)+' out=2']
        def artifact(names):
            for kind in ['device','sim']:
                for name in names:
                    seq.append('STUDIO_ARTIFACT '+kind+'/'+re.escape(name)+r' [1-9]\d* [0-9a-f]{64}')
        if ok:
            artifact(['Swift.o'])
            seq.append(f'STUDIO_PHASE Clang 0 in={count} out={count*2}')
            artifact([f'unit-{i+1}.o' for i in range(count)])
            seq.append(f'STUDIO_PHASE Link 0 in={2+2*count} out=2')
            artifact(['Result.ipa'])
        seq.append(r'SWB_OP sim aggregate '+('succeeded' if ok else 'failed')+r' events=[1-9]\d* tasks=[1-9]\d*')
        if ok:seq+=['SWB_SESSION_CLOSED sim 0','SWB_PLAN_PASS sim in-process']
        require(len(events)==len(seq),'unexpected stage count '+str(idx))
        for actual,pattern in zip(events,seq):
            require(re.fullmatch(pattern,actual),'unexpected stage '+actual[:100])
        if not ok:continue
        products={e.split()[1]:(int(e.split()[2]),e.split()[3]) for e in events if e.startswith('STUDIO_ARTIFACT ')}
        for kind,suffix in [('device','.ipa'),('sim','.sim.zip')]:
            path=folder/(export+suffix)
            expected_archives.add(path.name)
            require(path.stat().st_size<=2**25 and products[kind+'/Result.ipa']==(path.stat().st_size,sha(path.read_bytes())),'different export '+path.name)
    found={p.name for p in folder.iterdir() if re.fullmatch(r'(Orchard|Pulse)-\d+\.(ipa|sim\.zip)',p.name)}
    require(expected_archives==found,'extra or missing exports')
    return len(rows),len(found)
def verify_pair(folder):
    rootdir=Path(__file__).resolve().parents[1]
    sys.path[:0]=[str(rootdir/'native/swbuild'),str(rootdir/'scripts')]
    from verify_swbuild import REV,PINS
    from retag import commands,version
    reference=json.loads((folder/'service-studio.json').read_bytes(),object_pairs_hook=unique)
    pins=json.loads((folder/'service-Package.resolved').read_bytes(),object_pairs_hook=unique)['pins']
    require(sha(json.dumps(pins,sort_keys=True).encode())==PINS,'changed Swift Build dependencies')
    info=(folder/'service-host.txt').read_text(encoding='utf8')
    require(REV in info and 'Target: arm64-apple-macosx' in info,'unknown Swift Build revision or host')
    log=(folder/'service-studio.log').read_text(encoding='utf8').splitlines()
    source=(folder/'service-source.txt').read_text(encoding='utf8').strip()
    require(re.fullmatch(r'[0-9]+ [a-f0-9]{64}',source) and
        len([x for x in log if re.fullmatch('STUDIO_FRAMEWORK_PAIR [0-9]+ '+source.split()[1],x)])==1,'service source mismatch')
    for key,target in [('sim','IOSSIMULATOR'),('device','IOS')]:
        item=reference[key]
        sdk=item['sdk']
        require(item['platform']==target and item['minimum']=='18.0' and item['arch']=='arm64' and
                int(sdk.split('.')[0])>=26 and item['size']>1000000,'bad SDK metadata')
        require(log.count('STUDIO_SERVICE '+key+' arm64 '+target+' '+sdk+' '+item['binary']+' 132')==1 and
            log.count('STUDIO_METADATA '+key+' arm64 '+target+' '+sdk+' objc True')==1 and
            log.count('RESULT '+key+'-OrchidPlan 0')==1,'build log mismatch')
        loads=(folder/('service-'+key+'-OrchidPlan.txt')).read_text(encoding='utf8')
        require(re.findall(r'^\s*platform (\S+)',loads,re.M)==[target] and
            re.findall(r'^\s*sdk (\S+)',loads,re.M)==[sdk] and
            re.findall(r'^\s*minos (\S+)',loads,re.M)==['18.0'] and 'AppKit.framework' not in loads,
            'changed service inspection')
    fingerprints=(folder/'simulator-sha256.txt').read_text().splitlines()
    require(len(fingerprints)==6 and len(set(fingerprints))==6 and
            fingerprints[-1]==reference['sim']['binary']+'  work/iphonesimulator/Payload/Orchid.app/Frameworks/OrchidPlan.framework/OrchidPlan','simulator service mismatch')
    with zipfile.ZipFile(folder/'Orchid-resign.ipa') as z:
        root='Payload/Orchid.app/'
        info=plistlib.loads(z.read(root+'Info.plist'))
        require(info['MinimumOSVersion']=='18.0' and int(info['CFBundleVersion'])>=24,'not a Studio editor')
        spec=reference['device']
        raw=z.read(root+'Frameworks/OrchidPlan.framework/OrchidPlan')
        require(sha(raw)==spec['binary'] and len(raw)==spec['size'] and
                sha(z.read(root+'SwiftBuild-Notices.txt'))==spec['notices'],'device service mismatch')
        require([struct.unpack_from('<III',raw,off+8) for cmd,off,size in commands(raw) if cmd==0x32]==
            [(2,version('18.0'),version(spec['sdk']))],'bad device LC_BUILD_VERSION')
        require(len(spec['specs'])==132 and spec['specs']==reference['sim']['specs']==
                {p[len(root):]:sha(z.read(p)) for p in z.namelist() if p.endswith('.xcspec')},'model resources differ')
    print('STUDIO_PAIR_PASS',reference['device']['sdk'],reference['sim']['sdk'])
def negatives(folder,external=False):
    rows=json.loads((folder/'studio-events.json').read_bytes())
    count=0
    for i,tx in enumerate(rows):
        events=tx['events']
        for j in range(len(events)):
            for bad in [events[:j]+events[j+1:],events[:j]+[events[j]]+events[j:]]:
                changed=rows[:i]+[dict(tx,events=bad)]+rows[i+1:]
                try:check(folder,external,changed)
                except ValueError:count+=1
                else:raise ValueError('accepted event mutation')
    print('STUDIO_NEGATIVES_PASS',count)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--capture',type=Path)
    p.add_argument('--external',action='store_true')
    p.add_argument('--pair',action='store_true')
    p.add_argument('--negative',action='store_true')
    args=p.parse_args()
    if args.capture:capture(args.capture,args.folder)
    if args.pair:verify_pair(args.folder)
    print('STUDIO_GRAPH_PASS',*check(args.folder,args.external))
    if args.negative:negatives(args.folder,args.external)
