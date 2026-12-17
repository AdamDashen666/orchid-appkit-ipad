"""Compare an unmodified GUI work session with the independent dependency and class probes."""
import argparse,hashlib,json,re
from collections import Counter
from pathlib import Path
from verify import inspect as check_gui,markers
from verify_loader import write_csv
from verify_principal import MAIN,IDE,signature,check,read,csv_rows,LAUNCHER_SHA,KIT_SHA,IMAGE_SET,identity

STEPS=['xed','distance','source','build']
def safe(path):
    return type(path) is str and re.fullmatch(r'[a-zA-Z0-9_./+ @()-]+',path) and not set(path.split('/'))&{'','.','..'}
def number(n):return type(n) is int and n>0

def compare(data,ide,log,evidence):
    pid=data['pid']
    check(number(pid) and data['version']==ide['version']=='27.3' and
          data['originals']==[LAUNCHER_SHA,KIT_SHA],'unknown stock version or process')
    entries=data['entries']
    frames=data['frames']
    check([f['stage'] for f in frames]==STEPS and 2<=len(entries)<2000,'unexpected activity records')
    observed=set()
    for i,frame in enumerate(frames):
        names=frame['images']
        t=frame['second']
        check(number(frame['pid']) and frame['pid']==pid and type(t) in (int,float) and t>0 and
              all(safe(s) for s in names) and names==sorted(set(names)) and {MAIN,IDE}<=set(names),
              'missing launcher or unexpected mapped image')
        check(log.count('ACTIVITY_FRAME '+frame['stage']+f' {t} {pid} {len(names)}')==1,'frame transcript')
        if i:check(frames[i-1]['second']<t,'unordered checkpoints')
        if i<3:
            candidates=[r['apps'] for r in ide['samples'] if r['second']==t]
            check(len(candidates)==1 and len(candidates[0])==1 and
                [('main',2),('distance',2),('main',1)][i] in markers(candidates[0][0]),'unconfirmed GUI sample')
        observed.update(names)
    tools=data['tools']
    check([r['stage'] for r in tools if r['stage']!='during']==STEPS and
          [r['stage'] for r in tools[3:-1]]==['during']*(len(tools)-4) and 5<=len(tools)<=600,'process timing')
    check(log.count(f'ACTIVITY_MEASURE {len(entries)} {len(tools)}')==1,'tool transcript')
    samples={}
    for row in tools:
        ids=set()
        for task,parent,path in row['selected']:
            check(number(task) and task not in ids and type(parent) is int and parent>=0 and task!=parent and
                 (task==pid)==(path==MAIN) and safe(path) and path in entries and entries[path]['filetype']==2,
                 'unknown process or non-executable')
            ids.add(task)
            key=(path,task,parent)
            samples.setdefault(key,Counter())[row['stage']]+=1
    check(set(entries)==observed|{k[0] for k in samples},'unobserved file')
    known=csv_rows(evidence/'Principal/combined.csv')
    prior={s['path']:s['sha256'] for s in known}
    check(len(known)==len(prior)==84 and identity(prior)==IMAGE_SET and prior[IDE]==KIT_SHA,'unknown image set')
    prior[MAIN]=LAUNCHER_SHA
    original={r['path']:r['hash'] for r in csv_rows(evidence/'Routes/routes.csv') if r['version']=='27.3'}
    check(len(original)==79 and all(prior[k]==v for k,v in original.items()),'original inputs differ')
    graph=read(next((evidence/'Xcode/Graph').glob('*/loader-27.3.json')))
    symbols=set(graph['appkitRequired'])
    shim=set((evidence/'Editor/iphoneos-exports.txt').read_text(encoding='utf8').splitlines())
    without_sdk=set(graph['appkitWithoutSDKProvider'])
    check(len(symbols)==535 and len(shim)==99 and len(symbols-shim)==473 and
          without_sdk <= symbols and len(without_sdk)==502 and len(without_sdk-shim)==442,
          'baseline changed')
    rows=[]
    appkit=set()
    static_seen=set()
    for path,item in sorted(entries.items()):
        check(item['arch'] in ['arm64','arm64e'] and type(item['filetype']) is int and item['filetype'] in (2,6,8)
              and 0<item['commands']<12000 and number(item['commands']) and signature(item['header']) and
              signature(item['sha']) and item['sha']==prior.get(path,item['sha']),'invalid entry or wrong binary')
        check(type(item['platforms']) is list and all(number(n) for n in item['platforms']),'bad platform list')
        imports=item['appkit']
        check(imports==sorted(set(imports)) and all(re.fullmatch(r'_[a-zA-Z0-9_$.]+',v) for v in imports),
              'invalid import list')
        if path not in observed:continue
        group='static' if path in original else 'principal' if path in prior else 'session'
        if group=='static':static_seen.update(imports)
        appkit.update(imports)
        rows.append(dict(path=path,group=group,arch=item['arch'],filetype=item['filetype'],
                         platforms=' '.join(map(str,item['platforms'])),**{f['stage']:path in f['images'] for f in frames},
                         appkit=len(imports),absent=len(set(imports)-shim),additional=len(set(imports)-symbols),
                         sha256=item['sha']))
    check(static_seen<=symbols and (set(original)-observed or static_seen==symbols),'Mac symbol set differs')
    processes=[dict(path=k[0],pid=k[1],parent=k[2],directChild=k[2]==pid,
                    **{key:sample[key] for key in ['xed','distance','source','during','build']},
                    sha256=entries[k[0]]['sha']) for k,sample in sorted(samples.items())]
    counts=dict(frames=[len(r['images']) for r in frames],active=len(observed),static=len(set(original)&observed),seenPrior=len(set(prior)&observed),
                extra=len(observed-prior.keys()),notSeen=sorted(set(prior)-observed),imports=len(appkit),
                missing=len(appkit-shim),newRequired=len(appkit-symbols),newMissing=len(appkit-symbols-shim),
                staticMissingShim=len(symbols-shim),staticMissingSDKAndShim=len(without_sdk-shim),
                commandSamples=len(tools),processes=len({k[1] for k in samples}),directChildren=len(
                    {k[1] for k in samples if k[2]==pid}),otherTools=sorted({Path(k[0]).name for k in samples if k[1]!=pid}))
    return rows,processes,counts

def verify(folder,evidence,dest):
    gui=check_gui(folder,True)
    check([gui]==read(folder/'result.json'),'different GUI observations')
    raw=(folder/'activity.json').read_bytes()
    data=json.loads(raw)
    log=(folder/'session.log').read_text(encoding='utf8').splitlines()
    check(log.count('ACTIVITY_COMPLETE '+str(len(data['entries']))+' '+hashlib.sha256(raw).hexdigest())==1,
          'missing final observation')
    rows,processes,counts=compare(data,read(folder/'ide.json'),log,evidence)
    dest.mkdir(exist_ok=True,parents=True)
    write_csv(dest/'active.csv',rows)
    if processes:write_csv(dest/'processes.csv',processes)
    (dest/'counts.json').write_text(json.dumps(counts,sort_keys=True,indent=2)+'\n',encoding='utf8')
    print('STOCK_GUI_FILES',counts)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('evidence',type=Path)
    p.add_argument('dest',type=Path)
    a=p.parse_args()
    verify(a.folder,a.evidence,a.dest)
