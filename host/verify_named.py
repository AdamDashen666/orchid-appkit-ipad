"""Replay the two Apple linker trials and cross-check recorded providers. No Apple binary needed."""
from pathlib import Path
import csv, collections, json, re, argparse, struct
from verify_install import VERSIONS, require

def unique(values):
    require(values == sorted(set(values)) and all(re.fullmatch(r'_[a-zA-Z0-9_$.]+',s) for s in values),'malformed symbol list')
    return set(values)

def inspect(folder,images,report=None,loader=None):
    def read(p):return (folder/p).read_text(encoding='utf8')
    raw=json.loads(read('link-study.json')) if report is None else report
    versions=raw['handles']
    require(versions and set(versions)<=set(VERSIONS),'unexpected host version')
    require(read('host.txt').splitlines()[0] in ['Xcode '+v for v in versions],'wrong active Xcode')
    union=unique(raw['strongNames'])
    indexed={}
    for f in images.glob('*/49513384835/Xcode_*.json'):
        image=json.loads(f.read_bytes())
        version=image['bundle']['CFBundleShortVersionString']
        require(version not in indexed,'duplicate reference '+version)
        indexed[version]=image
    roots=set()
    for version,handles in versions.items():
        require(set(handles)=={'main','IDEKit'} and version in indexed,'missing launch images')
        ref=indexed[version]
        for key,data in handles.items():
            names=unique(data['all'])
            strong=unique(data['strong'])
            earlier=ref['allImages'][ref['graphs'][key]['seed']]
            require(strong and strong<=names and names==set(earlier['appkit']),'independent import inventory mismatch '+version+' '+key)
            roots.update(strong)
    whole=loader is not None
    require(('direct' in raw)==whole,'incorrect experiment')
    if whole:
        direct=raw['direct']
        require(set(direct)==set(versions),'incomplete direct inventory')
        roots=set()
        versions={}
        for version,entries in direct.items():
            old,=loader.glob('Loader-*/loader-'+version+'.json')
            d=json.loads(old.read_bytes())
            imports=d['importAudit']['Xcode']
            require(len(entries)==imports['independent']==imports['commonSymbols'],'wrong direct inventory count')
            allnames=unique(sorted(e['name'] for e in entries))
            strong={e['name'] for e in entries if not e['weak']}
            require(all(type(e['weak']) is bool and e['owner'] for e in entries),'invalid linkage type')
            require({e['name'] for e in entries if e['owner']=='AppKit'}==set(raw['handles'][version]['main']['all']),'AppKit references inconsistent')
            require({e['name'] for e in entries if e['owner']=='ServiceManagement'}==set(indexed[version]['allImages']['main']['serviceManagement']),'service inventory mismatch')
            require(strong and '_OBJC_CLASS_$_IDEApplication' not in allnames,'unexpected principal import')
            roots.update(strong)
            versions[version]={'launcher':dict(all=allnames,strong=strong)}
    require(roots==union,'incomplete union')
    sdks=('iphoneos','iphonesimulator')
    require(set(raw['results'])==set(raw['sdk'])==set(sdks),'incomplete SDK comparison')
    log=read('link.log')
    lookup={}
    for sdk in sdks:
        require(re.fullmatch(r'\d+\.\d+(?:\.\d+)?',raw['sdk'][sdk]),'invalid SDK version')
        group=raw['results'][sdk]
        require(set(group)=={'sdk','bridge'},'incomplete linker trial')
        for flag,record in group.items():
            ok=unique(record['bound'])
            missing=unique(record['unresolved'])
            require(ok and (missing or whole) and not ok&missing and ok|missing==union,'missing or duplicate names')
            if missing:require('undefined symbol' in record['firstError'].lower(),'missing negative linker evidence')
            else:require(not record['firstError'],'unexpected error text')
            if whole:require(log.splitlines().count('PRINCIPAL_LINK_UNAVAILABLE '+sdk+' '+flag)==1,'unverified principal link')
            left=len(union)
            passes=record['passes']
            require(0<len(passes)<=len(union) and bool(len(passes)>1)==bool(missing),'invalid pass count')
            for i,item in enumerate(passes):
                count=item['reportedMissing']
                require(item['requested']==left and 0<=count<left and (count==0)==(i==len(passes)-1),'bad linker recovery')
                left-=count
            require(left==len(ok),'bad final link size')
            passes=[dict(requested=t['requested'],reportedMissing=t['reportedMissing']) for t in passes]
            line=f'STRONG_LINK {sdk} {flag} {len(union)} {len(ok)} {len(missing)} {passes}'
            require(log.splitlines().count(line)==1,'linker transcript mismatch')
            lookup[sdk,flag]=ok
        exports=set(read(sdk+'-exports.txt').split())
        require((lookup[sdk,'sdk']|exports)&union==lookup[sdk,'bridge'],'unexpected bridge provider set')
    obs=raw['panel']['observed']
    sim=raw['panel']['simulator']
    require('(M4)' in sim['device'] and sim['platform'] in ['26.2','26.5','27.2'],'unknown simulator')
    require(set(obs)==lookup['iphonesimulator','bridge'],'simulator address/name discrepancy')
    if whole:require('PANEL_CLASS_LOOKUP AppKit=1 principal=0' in read('panel.log'),'missing runtime class comparison')
    require(all(re.fullmatch('[A-Za-z0-9_.-]+',s) for s in obs.values()),'invalid provider image')
    require(all(provider=='AppKitShim' or symbol in lookup['iphonesimulator','sdk'] for symbol,provider in obs.items()),'provider outside simulator SDK controls')
    require('APPKIT_REFERENCE_BIND_PASS '+str(len(obs)) in log.splitlines(),'no positive simulator result')
    require(re.findall(r'LINK_PANEL_READY (\d+)',read('panel.log'))==[str(len(obs))] and 'UNRESOLVED_LINK' not in read('panel.log'),'panel transcript discrepancy')
    picture=(folder/'panel.png').read_bytes()
    require(len(picture)>10000 and picture.startswith(b'\x89PNG\r\n\x1a\n') and min(struct.unpack_from('>II',picture,16))>=768,'missing panel screenshot')
    rows=[]
    for version,handles in versions.items():
        for key,labels in handles.items():
            for sdk in sdks:
                names=set(labels['strong'])
                baseline=names&lookup[sdk,'sdk']
                bound=names&lookup[sdk,'bridge']
                missing=names-bound
                rows.append(dict(version=version,image=key,target=sdk,sdk=raw['sdk'][sdk],allNames=len(labels['all']),strong=len(names),
                    baseline=len(baseline),withBridge=len(bound),unresolved=len(missing),
                    runtime=sim['platform'] if sdk=='iphonesimulator' else '',
                    providers=json.dumps(dict(sorted(collections.Counter(obs[n] for n in bound).items()))) if sdk=='iphonesimulator' else ''))
    print('NAMED_LINK_CHECK',list(versions),len(union),len(lookup['iphoneos','sdk']),len(lookup['iphoneos','bridge']),sim['platform'],dict(collections.Counter(obs.values())))
    return rows

def export(folder,images,target,full=False,loader=None):
    rows=[]
    for f in sorted(folder.glob(('Direct' if loader else 'Named')+'-*/link-study.json')):
        rows.extend(inspect(f.parent,images,loader=loader))
    unique_keys={(row['version'],row['image'],row['target']) for row in rows}
    require(rows and len(unique_keys)==len(rows),'duplicate or absent comparisons')
    if full:require(len(rows)==(2 if loader else 4)*len(VERSIONS),'need all five versions')
    with target.open('w',encoding='utf-8-sig',newline='') as file:
        writer=csv.DictWriter(file,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ['folder','images','target']:parser.add_argument(key,type=Path)
    parser.add_argument('--full',action='store_true')
    parser.add_argument('--loader',type=Path,help='for full direct launcher trials, path to the SDK audit set')
    export(**vars(parser.parse_args()))
