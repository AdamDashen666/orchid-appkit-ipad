"""Replay layout, metadata, platform and library comparisons on recorded observations."""
from pathlib import Path
import json,sys,re,csv
from verify_install import require,sha,PROBE,verify_result
CASES=('converted','desktop','flat-mac','flat-ios-info','sim-marker','sim-paths','mac-shim')

def inspect(folder):
    data=json.loads((folder/'grid.json').read_bytes())
    ui=(folder/'probe-ui.log').read_text(encoding='utf8')
    log=(folder/'grid.log').read_text(encoding='utf8')
    require('MACPROBE_GRID_COMPLETE '+data['platform'] in log and '(M4)' in data['device'],'test incomplete')
    require('** TEST SUCCEEDED **' in ui and re.findall(r'PROBE_TOUCH_SENT (\d+)',ui)==['1','2','3'],'touch events missing')
    require(data['interaction']=='mouseDown 3' and (folder/'three-taps.png').stat().st_size>10000,'no touch response')
    cases=data['cases']
    require(set(cases)==set(CASES),'condition missing')
    binary={k:v['binary'] for k,v in cases.items()}
    for field in ('text','shim'):
        require(len({b[field] for b in binary.values()})==1 and sha(binary['converted'][field]),'different '+field)
    mac=binary['desktop']
    mobile=binary['converted']
    require(mac['metadata']!=mobile['metadata'] and mac['platform'][0]==1 and mobile['platform'][0]==7,'missing platform contrast')
    paths=mac['libraries']
    shortened=[re.sub(r'\.framework/Versions/[^/]+/','.framework/',p) for p in paths]
    flat='/System/Library/Frameworks/AppKit.framework/AppKit'
    bridge='@rpath/AppKitShim.framework/AppKitShim'
    require(shortened!=paths and flat in shortened and bridge in mobile['libraries'],'library fixture')
    require([p if p!=flat else bridge for p in shortened]==mobile['libraries'],'unexpected conversion')
    results=[]
    for name in CASES:
        b=binary[name]
        entry=cases[name]
        obs=entry['observation']
        require(b['layout']==('desktop' if name=='desktop' else 'flat'),'wrong layout')
        require(b['platform']==(mobile if name in ['sim-marker','sim-paths','converted'] else mac)['platform'],'wrong platform')
        require(b['metadata']==(mac if name in ['desktop','flat-mac'] else mobile)['metadata'],'unexpected metadata')
        require(b['libraries']==(mobile['libraries'] if name in ['mac-shim','converted'] else shortened if name=='sim-paths' else paths),'loads '+name)
        r=verify_result(obs,PROBE,positive=name=='converted')
        require(bool(obs['windowCallback'])==(name=='converted'),'unexpected callback')
        if name=='converted':
            require(r['install']==r['launch']==0 and r['namedProcess']=='YYY','positive control')
        else:
            require('Y' not in r['namedProcess'],'unexpected live process, review controls')
        diag=' '.join(obs.get('dyld',[]))
        missing=re.search(r'Library not loaded: ([^ ]+)',diag)
        crash=[]
        for d in entry.get('diagnostics',[]):
            require(str(d['pid']) in obs['launch']['message'],'unrelated crash')
            crash.append(str(d['exception'])+' '+str(d['namespace'])+' '+str(d['code']))
        require('MACPROBE_CONDITION '+name+' '+str(r['install'])+' '+str(r['launch'])+' '+str(r['windowCallback']) in log,'log mismatch')
        results.append(dict(runtime=data['platform'],case=name,platform=b['platform'][0],install=r['install'],launch=r['launch'],
                            processSamples=r['namedProcess'],window=obs['windowCallback'],missing=missing[1] if missing else '',
                            diagnostics=' | '.join(crash),text=b['text']))
    print('GRID_VERIFIED',data['platform'],data['interaction'],len(results))
    return results

def export(folder,dest):
    files=sorted(folder.glob('Grid-*/grid.json'))
    require(files,'no grid')
    rows=[]
    for f in files:rows.extend(inspect(f.parent))
    with dest.open('w',encoding='utf-8-sig',newline='') as stream:
        w=csv.DictWriter(stream,fieldnames=list(rows[0]))
        w.writeheader();w.writerows(rows)
if __name__=='__main__':export(*map(Path,sys.argv[1:3]))
