"""Verify the two-loader diagnostic controls and the in-place hashes.
Accept only matching pairs of input, Mac, and simulator observations. A preflight
is a path and platform observation, never proof of a full load or a launch.
"""
from pathlib import Path
from verify_entry import stock_hashes
from verify_install import require, sha, VERSIONS
import json, csv, re, hashlib, argparse, collections

CONTROLS=['Control-mac.dylib','Control-sim.dylib','MissingControl.dylib']
SAMPLE=['Xcode','IDEKit','IDEFoundation','DVTFoundation','DVTKit','DVTSystemPrerequisites','DVTSystemPrerequisitesUI']

def check_meta(device,host,system):
    require('iPad Pro' in device['device'] and '(M4)' in device['device'],'wrong simulator model')
    require(host!=system and system.startswith('Version '+device['platform']+' '),'expected different operating systems')

def validate_probe(data,name,bundle=False):
    require(data['name']==name and type(data['error'])==str,'wrong loader subject')
    for attr in ('loadedBefore','loadedAfter','readable','preflight'):
        require(type(data[attr]) is bool,'expected boolean loader observation')
    require(data['loadedBefore']==data['loadedAfter'],'an image was unexpectedly loaded')
    if bundle:require(not data['loadedBefore'] and data['readable'],'expected an unloaded readable file')
    msg=data['error'].lower()
    reason='accepted' if data['preflight'] else 'unspecified'
    if not data['preflight']:
        for tag,token in [('platform','incompatible platform'),('architecture','missing compatible arch'),
                        ('architecture','incompatible arch'),('architecture','no matching architecture'),
                        ('signature','code signature'),('format','not a mach-o'),('absent','no such file')]:
            if token in msg:
                reason=tag
                break
    if 'category' in data:
        marker=data['category']
        require(marker in ('accepted','platform','architecture','signature','format','absent','other'),'unknown category')
        require((marker=='accepted')==data['preflight'],'unexpected acceptance')
        if len(data['error'])<600:require(marker==('other' if reason=='unspecified' else reason),'inconsistent cause')
        return marker
    if reason=='absent' and len(data['error'])==600 and bundle:return 'truncated'
    return reason

def control(i,name,mac,mobile,modern=False):
    require(name==CONTROLS[i],'wrong control')
    validate_probe(mac,name,i!=2);validate_probe(mobile,name,i!=2)
    # On the macOS 27 / iOS simulator 27.2 host, both cross-target
    # controls preflight true. That result cannot establish platform support.
    expected=[[True,modern],[modern,True],[False,False]]
    require([mac['preflight'],mobile['preflight']]==expected[i],'control preflight mismatch')
    require(mac['readable']==mobile['readable']==(i!=2),'control file visibility')

def sample(folder,stored,d=None):
    if d is None:d=json.loads((folder/'preflight.json').read_bytes())
    log=(folder/'preflight.log').read_text(encoding='utf8').splitlines()
    require(d['mac']['simulator']==0 and d['mobile']['simulator']==1,'wrong preflight clients')
    check_meta(d['device'],d['mac']['system'],d['mobile']['system'])
    inputs=d['inputs']
    require(len(inputs)==len(d['mac']['checks'])==len(d['mobile']['checks'])>3,'missing data')
    require('PREFLIGHT_COMPLETE '+str(len(inputs)) in log,'preflight did not complete')
    rows=[]
    groups=collections.defaultdict(list)
    modern=d['device']['platform']=='27.2' and d['mac']['system'].startswith('Version 27.')
    for i,(item,a,b) in enumerate(zip(inputs,d['mac']['checks'],d['mobile']['checks'])):
        ver=item['version'];name=item['image']
        line=f"PREFLIGHT {ver} {name} host {a['preflight']} sim {b['preflight']} readable {b['readable']}"
        require(log.count(line)==1,'preflight log mismatch')
        require(item['hash']==item['finalHash'] and (sha(item['hash']) if i!=2 else item['hash'] is None),'input integrity mismatch')
        if i<3:
            require(ver=='control','control label')
            control(i,name,a,b,modern)
            continue
        require(ver in stored,'unexpected Xcode')
        if name=='Xcode':require(item['hash']==stored[ver],'launcher changed since installation test')
        arch='arm64' if 'arm64' in item['archs'] else 'arm64e'
        require(arch in item['archs'],'unexpected architecture')
        validate_probe(a,name,True)
        marker=validate_probe(b,name,True)
        groups[ver].append(name)
        rows.append(dict(version=ver,system=d['device']['platform'],name=name,arch=arch,mac=a['preflight'],
                         simulator=b['preflight'],category=marker,sha256=item['hash']))
    require(all(names==SAMPLE for names in groups.values()),'missing diagnostic files')
    print('PREFLIGHT_SAMPLE',list(groups),'files',len(rows),'Mac',sum(r['mac'] for r in rows),
          'simulator',sum(r['simulator'] for r in rows))
    return rows

def closure(file,stored,samples,original=None,d=None):
    if d is None:d=json.loads(file.read_bytes())
    v=d['version']
    check_meta(d['device'],d['host'],d['simulator'])
    require(v in stored and file.name==f'closure-{v}.json','bad graph version')
    data=(file.parent/f'loader-{v}.json').read_bytes()
    require(hashlib.sha256(data).hexdigest()==d['graph'],'graph file mismatch')
    graph=json.loads(data)
    paths=graph['paths']
    system=sorted(graph['missingPaths'])
    require(len(paths)==graph['summary']['images'] and len(system)==graph['summary']['unmatchedPaths'],'bad graph counts')
    if original:
        prior,=original.glob('*/loader-'+v+'.json')
        ref=json.loads(prior.read_bytes())
        require(ref['paths']==paths and ref['missingPaths']==system,'independent dependency scan disagrees')
    expected=[('control',s) for s in CONTROLS]+[('bundle',s) for s in sorted(paths)]
    expected+=[(t,s) for s in system for t in ('declared','flat')]
    require(expected==[(r['kind'],r['key']) for r in d['rows']],'missing, duplicate or reordered result')
    log=(file.parent/'graph-preflight.log').read_text(encoding='utf8').splitlines()
    require(f'CLOSURE_COMPLETE {v} {len(expected)}' in log,'did not complete')
    focus={r['name']:r for r in samples if r['version']==v}
    touched=set()
    rows=[]
    modern=d['device']['platform']=='27.2' and d['host'].startswith('Version 27.')
    for i,r in enumerate(d['rows']):
        kind,key,a,b=r['kind'],r['key'],r['mac'],r['mobile']
        name=key.split('/')[-1]
        if i<3:
            control(i,name,a,b,modern)
            continue
        bundle=kind=='bundle'
        host=validate_probe(a,name,bundle)
        mobile=validate_probe(b,name,bundle)
        if bundle:
            require(sha(r['hash']) and r['hash']==r['finalHash'] and r['arch']==paths[key]['arch'],'bad bundle result')
            if key=='MacOS/Xcode':require(r['hash']==stored[v],'original mismatch')
            if name in focus:
                other=focus[name]
                require((other['sha256'],other['arch'],other['mac'],other['simulator'],other['system'])==
                    (r['hash'],r['arch'],a['preflight'],b['preflight'],d['device']['platform']),'repeat mismatch '+name)
                touched.add(name)
        else:
            require(key.startswith(('/System/Library/','/usr/lib/')) and '..' not in key.split('/'),'unsafe metadata')
            flat=re.sub(r'\.framework/Versions/[^/]+/','.framework/',key)
            require(r['changed']==(flat!=key),'bad path comparison')
        rows.append(dict(version=v,system=d['device']['platform'],kind=kind,path=key,arch=r.get('arch',''),
                         mac=a['preflight'],simulator=b['preflight'],macReason=host,simReason=mobile,
                         pathChanged=r.get('changed',False),sha256=r.get('hash','')))
    require(set(focus)==touched,'repeat is missing a sample')
    for kind in ['bundle','declared','flat']:
        sub=[r for r in rows if r['kind']==kind]
        a=sum(r['mac'] for r in sub); b=sum(r['simulator'] for r in sub)
        why=dict(collections.Counter(r['simReason'] for r in sub))
        prefix=f'CLOSURE_PREFLIGHT {v} {kind} {len(sub)} host {a} simulator {b} reasons '
        require(prefix+str(why) in log,'log does not match observations')
        print('CLOSURE_VERIFIED',v,kind,len(sub),a,b,why)
    return rows

def output(path,rows):
    with path.open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def run(input,installs,target,full=False,graphs=None,original=None):
    stored=stock_hashes(installs)
    samples=[]
    for d in sorted(input.glob('Preflight-*/preflight.json')):
        samples.extend(sample(d.parent,stored))
    require(samples and len(samples)==len({(r['version'],r['name']) for r in samples}),'missing or duplicate samples')
    if full:require(sorted({r['version'] for r in samples})==list(VERSIONS),'require all versions')
    if graphs:
        rows=[]
        for p in sorted(graphs.glob('Closure-*/closure-*.json')):
            rows.extend(closure(p,stored,samples,original))
        require(rows and len(rows)==len({(r['version'],r['kind'],r['path']) for r in rows}),'duplicate or missing graph')
        if full:require(sorted({r['version'] for r in rows})==list(VERSIONS),'missing conditional graph')
        output(target.with_name(target.stem+'-graph.csv'),rows)
        paths={v:{r['path'] for r in rows if r['kind']=='flat' and r['version']==v} for v in {r['version'] for r in rows}}
        common=set.intersection(*paths.values())
        for kind in ['declared','flat']:
            passed={v:{r['path'] for r in rows if r['kind']==kind and r['version']==v and r['simulator']} for v in paths}
            print('COMMON_SYSTEM_PATHS',len(common),kind,'all accepted',len(set.intersection(*passed.values())),
                  'all rejected',len(common-set.union(*passed.values())))
    output(target,samples)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ['input','installs','target']:p.add_argument(k,type=Path)
    p.add_argument('--full',action='store_true')
    p.add_argument('--graphs',type=Path)
    p.add_argument('--original',type=Path)
    run(**vars(p.parse_args()))
