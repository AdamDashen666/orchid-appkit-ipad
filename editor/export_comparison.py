"""Compare independent exports and build receipts from identical simulator applications."""
from pathlib import Path
import argparse,json,hashlib,re,sys
from studio_records import check,require
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'host'))
from verify_loader import write_csv

def load(p):return json.loads(p.read_bytes())
def sha(b):return hashlib.sha256(b).hexdigest()
def inspect(folder):
    require(check(folder)==(6,10),'unexpected number of builds or exports')
    meta=load(folder/'selected.json')
    require(re.fullmatch('iPad Pro (11|13)-inch [(]M4[)]',meta['device']) and
            meta['runtime'] in ('18.5','26.2','26.5','27.2'),'unexpected runtime')
    name=meta['device'].split()[2][:2]
    require(meta['deviceType']=='com.apple.CoreSimulator.SimDeviceType.iPad-Pro-'+name+'-inch-M4-8GB'
            and meta['runtimeID']=='com.apple.CoreSimulator.SimRuntime.iOS-'+meta['runtime'].replace('.','-'),
            'different M4 or runtime profile')
    files={}
    for p in folder.iterdir():
        if re.fullmatch(r'(Orchard-0[1-4]|Pulse-01)\.(ipa|sim\.zip)|TrailStats-01\.wasm',p.name):
            files[p.name]=(p.stat().st_size,sha(p.read_bytes()))
    require(len(files)==11,'incomplete export list')
    objects={}
    for n,row in enumerate(load(folder/'studio-events.json'),1):
        for line in row['events']:
            if not line.startswith('STUDIO_ARTIFACT ') or 'Result.ipa' in line:continue
            _,path,size,h=line.split()
            objects[(n,path)]=(int(size),h)
    require(len(objects)==22,'wrong number of intermediate receipts')
    return meta,files,objects

def compare(base,folders,dest):
    same=(base/'simulator-sha256.txt').read_bytes()
    require(len(same.splitlines())==6,'incorrect executable count')
    _,reference,records=inspect(base)
    table=[]
    matched=[]
    ids=set()
    for folder in [base,*folders]:
        require(same==(folder/'simulator-sha256.txt').read_bytes(),'different input')
        meta,files,objects=inspect(folder)
        ident=(meta['device'],meta['runtime'])
        require(ident not in ids and records.keys()==objects.keys() and reference.keys()==files.keys(),
                'duplicated profile or mismatched artifact list')
        ids.add(ident)
        def row(stage,step,item,current,original):
            table.append(dict(device=ident[0],runtime=ident[1],stage=stage,step=step,
                       item=item,bytes=current[0],sha256=current[1],reference=original[1],exact=current==original))
        for key,value in sorted(files.items()):row('export','',key,value,reference[key])
        for key,value in sorted(objects.items()):row('object',key[0],key[1],value,records[key])
        equal=sum(files[k]==reference[k] for k in files)
        swift=sum(objects[k]==records[k] for k in objects if k[1].endswith('Swift.o'))
        clang=sum(objects[k]==records[k] for k in objects if not k[1].endswith('Swift.o'))
        print('SAME_EXPORTS',*ident,'files',equal,'of 11, Swift objects',swift,'of 10, Clang objects',clang,'of 12')
        matched.append((equal,swift,clang))
    write_csv(dest,table)
    return matched

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('base',type=Path)
    p.add_argument('destination',type=Path)
    p.add_argument('replays',type=Path,nargs='+')
    p.add_argument('--release',action='store_true',help='require the complete published M4 test matrix')
    a=p.parse_args()
    result=compare(a.base,a.replays,a.destination)
    if a.release:
        require([d.name for d in a.replays]==['Retest-'+v for v in ['18.5','26.2','26.5','27.2']],
                'unexpected order or incomplete profiles')
        require(result==[(11,10,12)]+[(11,0,12)]*4,'different output comparison')
        print('FIVE_PROFILE_EXPORT_CHECK_PASS')
