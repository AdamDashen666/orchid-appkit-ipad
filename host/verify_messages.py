"""Compare a fixed AppKit method sample. Spelling alone does not imply dispatch.
Section membership is a string intersection. It cannot identify a receiver, send or implementation.
"""
from collections import Counter
from pathlib import Path
import argparse,csv,hashlib,json,re,struct,zipfile

def require(ok,why):
    if not ok:raise ValueError(why)
def digest(b):return hashlib.sha256(b).hexdigest()
PLAN=Path(__file__).with_name('message_plan.txt')
def requests():
    result={}
    for line in PLAN.read_text(encoding='utf8').splitlines():
        name,*keys=line.split()
        require(re.fullmatch('[A-Za-z0-9]+',name) and name not in result and keys and
                len(set(keys))==len(keys) and all(re.fullmatch(r'[+-][a-zA-Z0-9:]+',s) for s in keys),'invalid probes')
        result[name]=keys
    require(len(result)==36 and sum(map(len,result.values()))==311,'unexpected count')
    return result

def section(raw):
    """Thin arm64 or a standard big-endian universal container. Return a single bounded C string section."""
    if raw[:4] in [b'\xca\xfe\xba\xbe',b'\xca\xfe\xba\xbf']:
        fat64=raw[3]==191
        count=struct.unpack_from('>I',raw,4)[0]
        size=32 if fat64 else 20
        require(1<=count<=16 and len(raw)>=8+count*size,'invalid fat table')
        candidates=[]
        for i in range(count):
            cpu,sub,p,n=struct.unpack_from('>IIQQ' if fat64 else '>IIII',raw,8+size*i)
            require(p>=8+count*size and n>=32 and p+n<=len(raw),'invalid fat slice')
            if cpu==0x100000c and sub&0xffffff==0:candidates.append(raw[p:p+n])
        require(len(candidates)==1,'expected unambiguous arm64 image')
        raw=candidates[0]
    require(len(raw)>=32,'missing header')
    magic,cpu,sub,_,count,size=struct.unpack_from('<6I',raw)
    require(magic==0xfeedfacf and cpu==0x100000c and sub&0xffffff==0 and
            0<count<=4096 and 32+size<=len(raw),'wrong format')
    off=32
    found=[]
    for i in range(count):
        require(off+8<=32+size,'short command')
        c,length=struct.unpack_from('<II',raw,off)
        require(length%8==0 and length>=8 and off+length<=32+size,'bad command')
        if c==0x19:
            require(length>=72,'short segment')
            countsec=struct.unpack_from('<I',raw,off+64)[0]
            require(72+countsec*80==length,'invalid section count')
            for j in range(countsec):
                base=off+72+80*j
                name,seg,_,n,p=struct.unpack_from('<16s16sQQI',raw,base)
                if name.rstrip(b'\0')==b'__objc_methname':
                    require(seg.rstrip(b'\0')==raw[off+8:off+24].rstrip(b'\0')==b'__TEXT' and
                            32+size<=p and 0<n<=64000000 and p+n<=len(raw),'invalid section')
                    found.append(raw[p:p+n])
        off+=length
    require(off==32+size and len(found)<=1,'ambiguous section')
    return found[0] if found else b''

def spelling(raw):
    pool=section(raw)
    requested={k[1:] for items in requests().values() for k in items}
    strings=set(pool.split(b'\0'))-{b''}
    return dict(sha=digest(raw),bytes=len(pool),unique=len(strings),
                shared=sorted(v for v in requested if v.encode() in strings))

def compare(data):
    plan=requests()
    require(digest(PLAN.read_text(encoding='utf8').encode())==data['plan'] and data['editorRun'].isdigit() and
            re.fullmatch('[0-9a-f]{64}',data['tar']) and re.fullmatch('[0-9a-f]{64}',data['image']),'unexpected input')
    allowed={k[1:] for items in plan.values() for k in items}
    sources=data['sections']
    require(set(sources)=={'Orchid','Xcode','IDEKit'},'unexpected section sample')
    for name,s in sources.items():
        require(re.fullmatch('[0-9a-f]{64}',s['sha']) and s['bytes']>=s['unique']>=len(s['shared']) and
                s['shared']==sorted(set(s['shared'])&allowed),'unknown section')
        if name!='Xcode':require(len(s['shared'])>=10,'missing sample')
    require(data['originals']=={n:sources[n]['sha'] for n in ['Xcode','IDEKit']},'changed original')
    require('(M4)' in data['device']['device'] and data['sim']['system'].startswith('Version '+data['device']['platform']+' '),'wrong simulator')
    for side in ['mac','sim']:
        r=data[side]
        require(r['simulator'] is (side=='sim') and r['width']==8 and r['pid']>0,'wrong runtime')
        classes=r['classes']
        require(set(classes)==set(plan),'missing class observations')
        for name,keys in plan.items():
            c=classes[name]
            require(c['found'] is bool(c['image']) and set(c['methods'])==set(keys),'bad class metadata')
            for k,v in c['methods'].items():
                require(v=={} or (c['found'] and v['owner'] and len(v['types'])==3+k.count(':') and
                        all(type(t)==str and t for t in v['types'])),'unexpected encoding '+name+' '+k)
        require(not classes['OrchidAbsentControl']['found'] and not classes['NSObject']['methods']['-orchidAbsentControl:']
                and classes['NSObject']['methods']['-init']['types']==['@','@',':'],'failed runtime controls')
        require(classes['NSApplication']['image']==('AppKitShim' if side=='sim' else 'AppKit') and
                classes['NSApplication']['methods']['+sharedApplication'],'unexpected framework')
    rows=[]
    for name,keys in plan.items():
        if name in ['NSObject','OrchidAbsentControl']:continue
        for k in keys:
            a,b=[data[s]['classes'][name]['methods'][k] for s in ('mac','sim')]
            outcome=('noMacMethod' if not a else 'noClass' if not data['sim']['classes'][name]['found'] else
                'noMethod' if not b else 'same' if a['types']==b['types'] else 'different')
            rows.append(dict(receiver=name,method=k,status=outcome,
                mac=' '.join(a.get('types',[])),sim=' '.join(b.get('types',[])),
                macOwner=a.get('owner',''),simOwner=b.get('owner',''),
                **{label:k[1:] in sources[label]['shared'] for label in ['Orchid','Xcode','IDEKit']}))
    return rows

def summary(rows):
    return {label:dict(sorted(Counter(r['status'] for r in rows if label=='all' or r[label]).items()))
            for label in ['all','Orchid','Xcode','IDEKit']}

def check(folder,editor=None,original=None,output=None):
    d=json.loads((folder/'messages.json').read_bytes())
    rows=compare(d)
    counts=summary(rows)
    log=(folder/'messages.log').read_text(encoding='utf8').splitlines()
    require(log.count('MESSAGE_PASS '+json.dumps(counts,sort_keys=True))==1,'log mismatch')
    if editor:
        hashes={line.split()[-1].split('/')[-1]:line.split()[0] for line in
                (editor/'simulator-sha256.txt').read_text().splitlines()}
        require(d['image']==hashes['AppKitShim'] and d['sections']['Orchid']['sha']==hashes['Orchid'],'other simulator build')
        with zipfile.ZipFile(editor/'Orchid-resign.ipa') as archive:
            own=spelling(archive.read('Payload/Orchid.app/Orchid'))
        require(all(d['sections']['Orchid'][k]==own[k] for k in ('bytes','unique','shared')),'different device method strings')
    if original:
        entries={item['image']:item['hash'] for path in (original/'Preflight').glob('*/preflight.json')
            for item in json.loads(path.read_bytes())['inputs'] if item['version']==d['version']}
        require({n:entries[n] for n in d['originals']}==d['originals'],'original build mismatch')
    if output:
        with output.open('w',encoding='utf8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    print('MESSAGE_AUDIT',d['version'],d['device'],counts)
    return rows

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    for key in ('editor','original','csv'):p.add_argument('--'+key,type=Path)
    a=p.parse_args()
    check(a.folder,a.editor,a.original,a.csv)
