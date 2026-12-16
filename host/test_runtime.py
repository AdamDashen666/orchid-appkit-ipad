"""Reject locally altered copies of CI metadata. No rewriting of source observations."""
from pathlib import Path
from verify_install import require
from verify_entry import stock_hashes, inspect as entry
from verify_preflight import sample, closure
from contextlib import redirect_stdout
import copy, io, sys, json

def exercise(check,raw,edits):
    with redirect_stdout(io.StringIO()):
        check(raw)
        for path,substitute in edits:
            d=copy.deepcopy(raw)
            group=d
            for key in path[:-1]:group=group[key]
            group[path[-1]]=substitute
            try:check(d)
            except ValueError:continue
            raise AssertionError('accepted modified field '+repr(path))
    return len(edits)
def test(root):
    digest=stock_hashes(root/'Install-Controls')
    total=0
    for record in sorted((root/'Entry').glob('Entry-*/entry.json')):
        d=json.loads(record.read_bytes())
        for key,t in d['trials'].items():
            if not key.startswith('Xcode-'):continue
            changes=[(('trials',key,'finalSHA256'),'a'*64),(('trials',key,'exit'),0),
                      (('trials',key,'observations'),[]),(('trials',key,'systemLog','sim','events'),4),
                      (('trials','mac','control',0,'foundationFromRuntime'),1),
                      (('trials','sim','control',0,'foundationFromRuntime'),0)]
            if t['reports']:changes.append((('trials',key,'reports',0,'pid'),-1))
            total+=exercise(lambda v:entry(record.parent,digest,v),d,changes)
    samples=[]
    for record in sorted((root/'Preflight').glob('Preflight-*/preflight.json')):
        d=json.loads(record.read_bytes())
        samples.extend(sample(record.parent,digest,d))
        changes=[(('mobile','checks',1,'preflight'),False),(('mac','checks',2,'readable'),True),
                 (('inputs',3,'finalHash'),'b'*64),(('mobile','checks',3,'loadedAfter'),True),
                 (('mobile','system'),d['mac']['system']),(('inputs',3,'image'),'my-launcher')]
        total+=exercise(lambda v:sample(record.parent,digest,v),d,changes)
    for record in sorted((root/'Closure').glob('Closure-*/closure-*.json')):
        d=json.loads(record.read_bytes())
        changes=[(('graph',),'0'*64),(('rows',3,'key'),'bad'),(('rows',3,'finalHash'),'c'*64),
                 (('rows',3,'mobile','loadedAfter'),True),(('rows',-1,'kind'),'bundle')]
        total+=exercise(lambda v:closure(record,digest,samples,root/'Loader',v),d,changes)
    require(total>0,'no inputs')
    print('LAUNCH_AND_PREFLIGHT_NEGATIVES_PASS',total,'in-memory variants')
if __name__=='__main__':test(Path(sys.argv[1]))
