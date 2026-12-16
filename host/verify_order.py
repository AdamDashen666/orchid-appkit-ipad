"""Check reordered tests of app-owned AppKit code in a host launch environment."""
from pathlib import Path
import json,re,sys
CASES={
    'Loose':'OrchidPackage',
    'First':'First.app/Contents/MacOS/OrchidPackage',
    'Bin':'bin/OrchidPackage',
    'Plain':'Plain/Data/Books/OrchidPackage',
    'Folder':'Pkg.folder/Contents/MacOS/OrchidPackage',
    'Contents':'PkgB/Contents/Other/OrchidPackage',
    'MacOS':'PkgC/Other/MacOS/OrchidPackage',
    'App':'PkgD.app/OrchidPackage',
    'Flat':'Flat.app/OrchidPackage',
    'NoInfo':'NoInfo.app/Contents/MacOS/OrchidPackage',
    'Deep':'Sample/Data/LongLocation/aaa/bbb/ccc/ddd/eee/OrchidPackage'
}
SEQUENCES=[
    'First Loose Bin Plain Folder Contents MacOS Loose App Flat NoInfo Deep First Loose'.split(),
    'Loose Loose First First Loose Deep App Bin Plain NoInfo Flat Contents Folder MacOS'.split()
]
STAGES=['main','shared','launched','visible','finished']
def require(test,message):
    if not test:raise ValueError(message)
def verify(data,log=None):
    digest=data['digest']
    require(re.fullmatch('[a-f0-9]{64}',digest) and data['cases']==CASES,'invalid input')
    require(set(data['host'])==set(CASES),'incomplete desktop control')
    states={}
    def review(row,sim,name):
        signals=row['steps']
        stages=[s['stage'] for s in signals]
        require(signals and STAGES[:len(stages)]==stages and len({s['pid'] for s in signals})==1,'unrecognized stage')
        require(all(s['simKey'] is sim and s['target']=='Mac' and s['system']==data['system'] and
                s['visible'] is (s['stage'] in ('visible','finished')) for s in signals),'cross-target result')
        require(row['before']==row['after']==digest,'bytes changed')
        require((row['exit']==0 and stages==STAGES and not row['abort']) or
                (sim and row['exit']==134 and row['abort'] and len(stages)<5),'unknown exit')
        if sim:states.setdefault(name,[]).append(row['exit'])
        return stages[-1]
    for name,row in data['host'].items():review(row,False,name)
    require(len(data['trials'])==len(SEQUENCES),'wrong trial count')
    for i,seq in enumerate(SEQUENCES):
        trial=data['trials'][i]
        require('(M4)' in trial['device']['device'] and [s['name'] for s in trial['rows']]==seq,'wrong order')
        for j,row in enumerate(trial['rows']):
            stage=review(row,True,row['name'])
            mark=f"ORDER {i} {j} {row['name']} {row['exit']} {stage}"
            if log is not None:require(log.count(mark)==1,'missing log marker')
    if log is not None:require(log.count('ORDER_COMPLETE 28')==1,'premature stop')
    for name,r in sorted(states.items()):print('ORDER_VERIFIED',name,*r)
def check(folder):
    verify(json.loads((folder/'order.json').read_bytes()),(folder/'order.log').read_text(encoding='utf-8').splitlines())
if __name__=='__main__':check(Path(sys.argv[1]))
