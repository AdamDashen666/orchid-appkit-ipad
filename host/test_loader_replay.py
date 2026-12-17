"""Mutation checks for the read-only full graph replay. No Apple executable is required."""
from pathlib import Path
from copy import deepcopy
import hashlib,json,sys,tempfile
from verify_load_closure import check,reference
from verify_frameworks import validate

def reject(fn,*args,**kwargs):
    try:fn(*args,**kwargs)
    except (ValueError,KeyError):return 1
    raise AssertionError('accepted altered evidence')

def test(folder,baseline):
    data=json.loads((folder/'read.json').read_bytes())
    log=(folder/'read.log').read_text(encoding='utf8').splitlines()
    _,_,table=reference(baseline)
    samples=list(table)
    valid=check(folder,baseline)
    total=0
    for i,record in enumerate(data['observations']):
        for name in ('status','final','process','mapped','readable','preflight','attempts'):
            row=deepcopy(record)
            if name=='status':row['status']=124
            if name=='final':row['final']='a'*64
            if name=='process':row['after']['pid']+=1
            if name=='mapped':row['after']['mapped']=not row['after']['mapped']
            if name=='readable':row['before']['readable']=not row['before']['readable']
            if name=='preflight':row['before']['preflight']=not row['before']['preflight']
            if name=='attempts':row['attempts']=[0,0]
            rows=data['observations'][:]
            rows[i]=row
            total+=reject(validate,dict(data,observations=rows),log=log,libraries=samples)
    original=json.loads((baseline/'closure-27.3.json').read_bytes())
    with tempfile.TemporaryDirectory(prefix='orchid-check-') as temp:
        b=Path(temp)
        (b/'loader-27.3.json').write_bytes((baseline/'loader-27.3.json').read_bytes())
        for row in original['rows']:
            if row['kind']!='bundle':continue
            for field in ('key','arch','hash'):
                keep=row[field]
                row[field]='a'*64 if field=='hash' else 'unexpected'
                buf=json.dumps(original).encode()
                (b/'closure-27.3.json').write_bytes(buf)
                total+=reject(reference,b,hashlib.sha256(buf).hexdigest())
                row[field]=keep
    if len(valid)!=78 or total!=804:raise ValueError('wrong test coverage')
    print('FULL_LOADER_NEGATIVES_PASS',total)
if __name__=='__main__':test(*map(Path,sys.argv[1:3]))
