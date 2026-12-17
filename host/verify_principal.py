"""Reconcile runtime class registration, loaded Mac images and independent simulator requests."""
import argparse,csv,hashlib,json,re
from pathlib import Path
from collections import Counter
from verify_routes import IDE,MAIN,check,get_graph,shorten
from verify_loader import write_csv
from verify_provider import TARGETS
from verify_frameworks import validate
from additional import NAMES,relative,MAIN as LAUNCHER_SHA,IDE as KIT_SHA,IMAGE_SET,identity

def read(p):return json.loads(p.read_bytes())
def csv_rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def signature(value):return isinstance(value,str) and re.fullmatch('[0-9a-f]{64}',value)
def class_chain(target,owner):
    return [{'class':target,'image':owner},{'class':'NSApplication','image':'AppKit'},
            {'class':'NSResponder','image':'AppKit'},{'class':'NSObject','image':'libobjc.A.dylib'}]

def trace(result,pids,control=False):
    check(type(result['exit']) is int and result['exit']==0 and signature(result['client']),'macOS client failed')
    before,pre,after=result['states']
    check([v['stage'] for v in result['states']]==['before','preflight','after'],'missing trace')
    pid=before['pid']
    check(pid not in pids and all(type(d['pid']) is int and d['pid']==pid>0
          and d['appkit'] is True and type(d['images']) is list and
          len(d['images'])==len(set(d['images']))<300 for d in result['states']),'process trace mismatch')
    pids.add(pid)
    initial=['Client'] if control else []
    check(before['chain']==pre['chain']==[] and before['images']==pre['images']==initial and
          pre['accepted'] is True,'different preflight')
    check(all(type(after[k]) is bool for k in ('opened','sameClass','address','sameImage')),'non-boolean results')
    if after['opened']:
        target,owner=('OrchidPrincipal','OrchidPrincipal.dylib') if control else ('IDEApplication',IDE)
        check(after['sameClass'] and after['sameImage'] and after['address'] and after['cause']=='none' and
              after['dependency']=='' and after['chain']==class_chain(target,owner) and owner in after['images'],
              'wrong class, image or inheritance')
        if control:check(set(after['images'])=={'Client',owner},'control not isolated')
    else:
        check(not control and not after['chain'] and not after['sameImage'] and not after['sameClass']
              and not after['address'] and after['cause'] in ('dependency','symbol','signature','format','architecture','other')
              and IDE not in after['images'],'unexpected rejection')
    return after

def correlate(original,version,item):
    sources=sorted((original/'Graph').glob('*/closure-'+version+'.json'))
    check(sources,'missing original')
    for sample in sources:
        reference=read(sample)
        other=sample.with_name('loader-'+version+'.json')
        check(hashlib.sha256(other.read_bytes()).hexdigest()==reference['graph'],'changed earlier scan')
        inputs={r['key']:r for r in reference['rows'] if r['kind']=='bundle'}
        check([inputs[p]['hash'] for p in (MAIN,IDE)]==item['before'] and
              inputs[IDE]['mac']['preflight'] is True,'different inspected host')
    static=read(other)
    _,_,routes=get_graph(static)
    match,=[r for r in csv_rows(original/'Results/frameworks.csv') if r['image']=='IDEKit' and r['version']==version]
    check(match['sha256']==inputs[IDE]['hash'] and match['opened']==match['principal']=='False','simulator control')
    return static,set(routes),match,{key:entry['hash']for key,entry in inputs.items()}

def inspect(folder,original,record=None,extra=False):
    doc=read(folder/'principal.json') if record is None else record
    versions=TARGETS[doc['profile']]
    check(set(versions)==set(doc['entries']) and re.fullmatch(r'\d+\.\d+(\.\d+)?',doc['system']),'versions or host')
    pids=set()
    trace(doc['control'],pids,True)
    lines=(folder/('read.log' if extra else 'principal.log')).read_text(encoding='utf8').splitlines()
    check(lines.count('PRINCIPAL_RECORDS '+doc['profile']+' '+str(len(versions)))==1 and
          len([s for s in lines if s.startswith('PRINCIPAL_RESULT ')])==2*len(versions),'missing transcript')
    table=[]
    observations=[]
    for v in versions:
        row=doc['entries'][v]
        check(row['before']==row['after'] and len(set(row['before']))==2 and all(signature(s) for s in row['before'])
              and row['required'] is False and row['exported'] is True and row['principal']=='IDEApplication'
              and row['mainNib']=='MainMenu','unexpected bundle metadata or symbol reference')
        check({'SharedFrameworks','Frameworks'}<=set(row['roots']) and len(set(row['roots']))==len(row['roots'])<=12 and
              all(re.fullmatch('[a-zA-Z0-9_./+-]+',s) and not set(s.split('/'))&{'','.','..'} for s in row['roots']),
              'unexpected client search paths')
        check(row['base']['client']==doc['control']['client']!=row['paired']['client'],'different base or duplicate client')
        graph,planned,sim,hashes=correlate(original,v,row)
        observed={}
        for mode in ('base','paired'):
            p=trace(row[mode],pids)
            expected='PRINCIPAL_RESULT '+v+' '+mode+' '+json.dumps(row[mode],sort_keys=True,separators=(',',':'))
            check(lines.count(expected)==1,'transcript mismatch')
            actual=set(p['images'])
            check(all(re.fullmatch(r'[A-Za-z0-9_./+ -]+',s) and not set(s.split('/'))&{'','.','..'} for s in actual),
                  'non-relative paths')
            if p['opened']:observed[mode]=actual
            table.append(dict(version=v,macOS=doc['system'],client=mode,pid=p['pid'],name=row['principal'],
                        linked=row['required'],exported=row['exported'],preflight=True,registeredAtPreflight=False,
                        opened=p['opened'],registered=p['sameClass'],matchedImage=p['sameImage'],cause=p['cause'],
                        dependency=p['dependency'],mapped=len(actual),static=len(planned),extra=len(actual-planned),
                        missing=len(planned-actual),simulation=sim['system'],simulatorOpened=False,
                        simPrincipal=False,simCause=sim['result'],kitSHA=row['before'][1]))
        check(set(observed)=={'base','paired'} and observed['base']==observed['paired'],'unknown or different load sets')
        actual=observed['paired']
        expected={'16.4':(72,74,3,1),'26.3':(71,74,4,1),'26.6':(75,79,5,1),
                  '27.1':(77,83,6,0),'27.2':(77,83,6,0),'27.3':(78,84,6,0)}
        check((len(planned),len(actual),len(actual-planned),len(planned-actual))==expected[v],'runtime counts differ')
        for key in sorted(planned|actual):
            refs=[name for name,d in graph['paths'].items() if name in planned and any(
                s.rsplit('/',1)[-1]==shorten(key) and s.startswith('@rpath/') for s in d['optional'])]
            duplicate=''
            if key not in actual:
                duplicate,=[k for k in actual & planned if hashes[k]==hashes[key]]
                check(shorten(key)==shorten(duplicate)=='libXCTestSwiftSupport.dylib','unexpected unmapped image')
            if key not in planned:check(refs,'missing optional reference for '+key)
            observations.append(dict(version=v,path=key,static=key in planned,inProcess=key in actual,
                                plannedSHA=hashes.get(key,''),sameBytesMappedAs=duplicate,
                                optionalReferrers=' | '.join(sorted(refs))))
        if v=='27.3':
            check(row['before']==[LAUNCHER_SHA,KIT_SHA] and identity(actual)==IMAGE_SET and
                  planned<=actual and actual-planned=={relative(n) for n in NAMES},'changed runtime set')
        print('MAC_PRINCIPAL',v,len(planned),len(actual),'new',len(actual-planned),'unmapped',len(planned-actual))
    return table,observations

def extras(folder,original,prior,observed):
    _,repeat=inspect(folder,original,extra=True)
    check(repeat==prior,'additional run has different image set')
    data=read(folder/'read.json')
    notes=read(folder/'extra.json')
    log=(folder/'read.log').read_text(encoding='utf8').splitlines()
    check(data['reference']==notes['setSHA']==IMAGE_SET and list(data['originals'])==['27.3'] and
          data['originals']['27.3']['sha']==LAUNCHER_SHA and data['device']['platform']=='27.2' and
          len(notes['images'])==len(NAMES) and log.count('EXTRA_SWEEP_COMPLETE 6')==1,'wrong additional sweep')
    extra=validate(data,log=log,libraries=NAMES)[3:]
    check(len({r['before']['pid']for r in data['observations']})==len(NAMES)+3,'reused test process')
    combined=csv_rows(original.parent/'ClosureLoads/load.csv')
    graph=read(next((original/'Graph').glob('*/loader-27.3.json')))
    allnames=set(graph['appkitRequired'])
    check(len(combined)==78 and len(allnames)==535,'unexpected baseline')
    refs={r['path']:r['optionalReferrers'] for r in observed if r['version']=='27.3' and not r['static'] and r['inProcess']}
    for entry in combined:entry.update(group='static',referrers='',appkitCount='',newAppKit='')
    for name,src,row in zip(NAMES,notes['images'],extra):
        arch=src['arch']
        names=src['appkit']
        check(src['path']==relative(name) and refs[src['path']] and arch in ('arm64','arm64e')
              and src['sha']==row['sha256'] and names==sorted(set(names)) and
              all(re.fullmatch(r'_[a-zA-Z0-9_$.]+',s) for s in names),'different library or reference')
        check(log.count(f"OPTIONAL_MAC {name} {arch} {len(names)} "+src['sha'])==1,'missing optional log')
        row.update(architecture=arch,path=src['path'],group='additional',referrers=refs[src['path']],
                   appkitCount=len(names),newAppKit=' | '.join(sorted(set(names)-allnames)))
        combined.append(row)
    check(len(combined)==84 and identity([r['path'] for r in combined])==IMAGE_SET,'runtime set is incomplete')
    print('MAC_SIM_LIBRARY_COMPARISON',len(combined),dict(Counter(r['result'] for r in combined)))
    return combined

def verify(folder,original,out):
    records=[];paths=[]
    for platform in TARGETS:
        rows,current=inspect(folder/('Principal-'+platform),original)
        records.extend(rows);paths.extend(current)
        if platform=='xcode-27':prior=current
    combined=extras(folder/'Additional-xcode-27',original,prior,paths)
    out.mkdir(exist_ok=True)
    for name,items in [('classes',records),('images',paths),('combined',combined)]:write_csv(out/(name+'.csv'),items)
    print('PRINCIPAL_REPLAY_PASS',len(records),len(paths),len(combined))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('original',type=Path)
    p.add_argument('out',type=Path)
    a=p.parse_args()
    verify(a.folder,a.original,a.out)
