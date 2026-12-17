"""Cross-check actual loader outcomes against restored in-place preflight observations."""
from pathlib import Path
import json,re,sys,csv
CONTROLS=['Control-sim.dylib','Control-mac.dylib','MissingControl.dylib']
LIBRARIES=['IDEKit','IDEFoundation','DVTFoundation','DVTKit','DVTSystemPrerequisites','DVTSystemPrerequisitesUI']
def require(ok,reason):
    if not ok:raise ValueError(reason)

def category(msg):
    if not msg:return 'none'
    for label,keys in [('platform',['incompatible platform','different platform']),('architecture',
        ['missing compatible arch','incompatible arch','no matching architecture','no suitable image found']),
        ('signature',['code signature']),('dependency',['library not loaded']),('symbol',['symbol not found']),
        ('absent',['no such file','image not found']),('format',['not a mach-o'])]:
        if any(v in msg.lower() for v in keys):return label
    return 'other'

def validate(data,preflight=None,log=None,*,libraries=None):
    stored={}
    if preflight:
        for f in Path(preflight).glob('Preflight-*/preflight.json'):
            p=json.loads(f.read_bytes())
            if p['device']['platform']!=data['device']['platform']:continue
            for origin,obs in zip(p['inputs'],p['mobile']['checks']):
                if origin['version']=='control':continue
                stored[origin['version'],origin['image']]=(origin['hash'],obs['preflight'])
        require(len(stored)>=7,'missing preflight reference')
    rows=data['observations']
    versions=data['originals']
    require((len(versions) in [1,2] or set(versions)=={'27.1','27.2','27.3'}) and '(M4)' in data['device']['device'],'unexpected test inputs')
    selected=LIBRARIES if libraries is None else libraries
    require(selected and len(selected)==len(set(selected)),'bad input sequence')
    require([(r['version'],r['name']) for r in rows]==[('control',s) for s in CONTROLS]+
            [(version,s) for version in versions for s in selected],'wrong framework sequence')
    for v,b in versions.items():
        require(re.fullmatch('[a-f0-9]{64}',b['sha']) and b['sha']==b['after'],'launcher changed')
        if preflight:require(stored[v,'Xcode'][0]==b['sha'],'launcher sample differs')
    summary=[]
    pids=set()
    for index,item in enumerate(rows):
        require(item.get('status')==0 and 'before' in item and 'after' in item,
                'incomplete request '+item['version']+' '+item['name']+' status='+str(item.get('status')))
        require(item.get('attempts',[0]) in ([[0],[124,0]] if index==0 else [[0]]),'unexpected retries')
        before,after=item['before'],item['after']
        require(before['pid'] not in pids,'non-independent loader requests')
        pids.add(before['pid'])
        v,name=item['version'],item['name']
        require(before['stage']=='before' and after['stage']=='after' and before['pid']==after['pid']>0,'isolated call did not finish')
        require(before['name']==after['name']==name and before['simulator']==1 and
                before['system'].startswith('Version '+data['device']['platform']+' '),'wrong target')
        require(all(type(d[k])==bool for d,fields in [(before,['principal','preflight','readable','mapped']),
            (after,['principal','opened','mapped'])] for k in fields),'untyped observation')
        require(not before['principal'] and not before['mapped'] and before['readable']==(index!=2),'unexpected initial state')
        require(item['status']==0 and item['sha']==item['final'] and
            (item['sha'] is None if index==2 else bool(re.fullmatch('[a-f0-9]{64}',item['sha']))),'changed input')
        require(after['opened']==after['mapped'] and (not after['opened'])==bool(after['error']),'handle/image disagreement')
        require(after['value']==(42 if index==0 else 0),'control execution')
        if index<3:
            require(after['opened']==(index==0) and not after['principal'],'bad controls')
            require(category(after['error'])==['none','platform','absent'][index],'unexpected control rejection')
            if index!=1:require(before['preflight']==(index==0),'uncalibrated preflight')
        if index>=3 and preflight:
            require(stored[v,name]==(item['sha'],before['preflight']),'preflight sample mismatch')
        if not after['opened']:require(not after['principal'],'unexpected principal after failed call')
        reason=category(after['error'])
        line=f"FRAMEWORK_OPEN {v} {name} {before['preflight']} {after['opened']} {after['principal']} {reason}"
        if log is not None:require(log.count(line)==1,'log mismatch')
        summary.append(dict(version=v,system=data['device']['platform'],image=name,preflight=before['preflight'],
            opened=after['opened'],principal=after['principal'],result=reason,sha256=item['sha']))
    if log is not None:require(log.count('FRAMEWORK_COMPLETE '+str(len(rows)))==1,'no run completion')
    print('FRAMEWORK_REVIEW',list(versions),len(rows)-3,'preflight',sum(t['preflight'] for t in summary[3:]),
          'loaded',sum(t['opened'] for t in summary[3:]),'principal',sum(t['principal'] for t in summary[3:]))
    return summary
def check(folder,preflight):
    return validate(json.loads((folder/'read.json').read_bytes()),preflight,(folder/'read.log').read_text(encoding='utf8').splitlines())
def export(folder,preflight,output):
    entries=[]
    for p in sorted(folder.glob('Read-*')):entries+=check(p,preflight)
    require({v['version'] for v in entries}=={'16.4','26.3','26.6','27.1','27.2','control'} and len(entries)==39,'incomplete versions')
    with output.open('w',encoding='utf8',newline='') as f:
        writer=csv.DictWriter(f,list(entries[0]))
        writer.writeheader()
        writer.writerows(entries)
if __name__=='__main__':
    if len(sys.argv)==4:export(*(Path(a) for a in sys.argv[1:]))
    else:check(Path(sys.argv[1]),Path(sys.argv[2]))
