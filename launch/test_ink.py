"""Offline positive and negative checks against the recorded Ink control."""
import json,sys
from pathlib import Path
from tempfile import TemporaryDirectory
from compare_ink import compare,Difference

def verify(folder):
    mobile=folder/'mobile'
    mac=folder/'desktop'
    if len(compare(mobile,mac))!=2:raise RuntimeError('incomplete image comparison')
    names=['Ink-steps.json']+[f'Ink-{n}.{ext}'for n in (42,49) for ext in ('json','rgba')]
    with TemporaryDirectory() as d:
        out=Path(d)
        original={name:(mobile/name).read_bytes() for name in names}
        for name,raw in original.items():(out/name).write_bytes(raw)
        n=0
        def reject(name,replacement):
            nonlocal n
            path=out/name
            if replacement is None:path.unlink()
            else:path.write_bytes(replacement)
            try:compare(out,mac)
            except Difference:n+=1
            else:raise RuntimeError('accepted changed '+name)
            finally:path.write_bytes(original[name])
        for name in names:reject(name,None)
        for steps in [b'[42,49]',b'[42,49.0,42]',b'[42,49,42,49]',b'[42,42,49]']:
            reject('Ink-steps.json',steps)
        for km in (42,49):
            image=f'Ink-{km}.rgba'
            a=original[image]
            reject(image,a[:-1])
            reject(image,a+b'!')
            reject(image,a[:-1]+bytes([a[-1]^1]))
            reject(image,original[f'Ink-{91-km}.rgba'])
            report=f'Ink-{km}.json'
            first=original[report]
            reject(report,b'{"km":0,'+first[1:])
            reject(report,b'{{')
            reject(report,b' '*32769)
            for field,new in [('isolated',True),('cleared',0),('closed',[]),('abi',{}),('source','')]:
                r=json.loads(first)
                r[field]=new
                reject(report,json.dumps(r).encode())
            (out/report).write_text(json.dumps(json.loads(first),indent=2),encoding='utf8')
        if len(compare(out,mac))!=2 or n!=33:raise RuntimeError('check count')
        print('INK_DOCUMENTS_PASS simulator and reformatted reports, rejected',n)

def regression(failed):
    log=(failed/'50146768869/desktop.log').read_text(encoding='utf8')
    if log.count('INK_GRAPHICS 1 1 1 9 1 1')!=2:raise ValueError('missing original element trace')
    old=failed/'50147454635'
    try:compare(old/'mobile',old/'desktop')
    except Difference:pass
    else:raise ValueError('accepted the broken client')
    changes=[]
    for state,expected in [(42,31),(49,41)]:
        hosts=[old/k for k in ['desktop','mobile']]
        left,right=[json.loads((p/f'Ink-{state}.json').read_bytes()) for p in hosts]
        if {k for k in left.keys()|right.keys() if left.get(k)!=right.get(k)}!={
                 'abi','closed','elements','closedElements'}:
            raise ValueError('incorrect first comparison')
        if left['closed']!=right['closed']+[left['open'][0]] or (left['elements'],right['elements'])!=(9,8):
            raise ValueError('unexpected path difference')
        methods={k:(v,right['abi'].get(k)) for k,v in left['abi'].items() if v!=right['abi'].get(k)}
        if methods!={'NSPasteboard -releaseGlobally':('Vv16@0:8','v16@0:8')}:
            raise ValueError('unexpected type encoding difference')
        a,b=[(p/f'Ink-{state}.rgba').read_bytes() for p in hosts]
        if len(a)!=len(b) or len(a)!=800*336*4:raise ValueError('incomplete raw image')
        count=sum(a[i:i+4]!=b[i:i+4] for i in range(0,len(a),4))
        if count!=expected:raise ValueError('incorrect original pixel difference')
        changes.append(count)
    print('INK_TRIALS_REPRODUCED',changes)

if __name__=='__main__':
    folder=Path(sys.argv[1])
    regression(folder.parent/'Trials')
    verify(folder)
