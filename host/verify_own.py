"""Interpret preflight and actual execution of self-owned targets separately."""
from pathlib import Path
from verify_install import require,sha
import json,sys,csv
NAMES=['Control-mac.dylib','Control-sim.dylib','MissingControl.dylib','OwnMacFoundation.dylib',
       'OwnSimFoundation.dylib','OwnMacWindow.dylib','OwnSimView.dylib']
PLAT=[1,7,0,1,7,1,7]
def verify(data,log=None):
    rows=[]
    require('iPad Pro' in data['device']['device'] and '(M4)' in data['device']['device'],'expected iPad simulator')
    require([r['name'] for r in data['inputs']]==NAMES,'input fixture order')
    for k,target in [('mac',1),('sim',7)]:
        require(set(data[k])==set(NAMES),'test omitted')
        for i,n in enumerate(NAMES):
            v=data[k][n]
            meta=data['inputs'][i]
            require(v['index']==i and v['main']==target and v['simulator']==(target==7),'wrong observer')
            require(v['preflight'] in (0,1) and v['opened'] in (0,1),'invalid result')
            if PLAT[i]:
                require(sha(meta['hash']) and meta['finalHash']==meta['hash'],'changed fixture')
                require(meta['platform']==('MACOS' if PLAT[i]==1 else 'IOSSIMULATOR'),'unexpected target metadata')
                for system,expected in [('Foundation',i>=3),('AppKit',i==5),('UIKit',i==6)]:
                    require(any('/'+system+'.framework/' in a for a in meta['dependencies'])==expected,'wrong fixture dependencies')
            else:require(not v['opened'] and not v['preflight'],'incorrect absent-image result')
            if PLAT[i]==target:require(v['opened'] and v['preflight'],'native control failed')
            if v['opened']:
                require(v['verifiedOwner']==1 and v['fixture']==PLAT[i] and v['answer']==42 and v['reason']=='none',
                        'could not prove that the fixture was called')
            else:
                require(v['verifiedOwner']==v['answer']==v['fixture']==0 and v['reason']!='none','unexpected execution')
            if log is not None:
                line=f"OWN_LOAD {k} {n} {v['preflight']} {v['opened']} {v['reason']} {v['answer']}"
                require(log.count(line)==1,'log mismatch')
            rows.append(dict(host=data['host'],runtime=data['device']['platform'],observer=k,name=n,platform=PLAT[i],
                        preflight=v['preflight'],opened=v['opened'],owner=v['verifiedOwner'],answer=v['answer'],reason=v['reason']))
    if log is not None:require('OWN_COMPLETE 14' in log,'missing end')
    print('OWNED_DYLIB_TEST',data['device']['platform'],len(rows),'correct loads',sum(r['owner'] for r in rows),
          'preflight only',sum(r['preflight'] and not r['opened'] for r in rows))
    return rows
def export(root,csvfile):
    rows=[]
    for p in sorted(root.glob('Own-*/own-load.json')):
        rows.extend(verify(json.loads(p.read_bytes()),(p.parent/'own-load.log').read_text(encoding='utf8').splitlines()))
    require(rows and len({(r['runtime'],r['observer'],r['name']) for r in rows})==len(rows),'missing or repeated results')
    with csvfile.open('w',encoding='utf-8-sig',newline='') as f:
        out=csv.DictWriter(f,fieldnames=rows[0])
        out.writeheader();out.writerows(rows)
if __name__=='__main__':export(*map(Path,sys.argv[1:3]))
