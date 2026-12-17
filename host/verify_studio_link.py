"""Check the stock import lists against both shipping AppKitShim builds and a simulated address panel."""
from pathlib import Path
from collections import Counter
from verify_install import require,sha
from verify_loader import check as graph_check, write_csv
from verify_named import unique
import re,hashlib,struct,json,zipfile,plistlib,argparse

def digest(data):return hashlib.sha256(data).hexdigest()
def inspect(folder,editor,original=None,activity=None):
    read=lambda file:(folder/file).read_text(encoding='utf8')
    data=json.loads(read('bindings.json'))
    log=read('studio-link.log').splitlines()
    v=data['version']
    require(re.fullmatch(r'\d+\.\d+(?:\.\d+)?',v) and data['run'].isdigit(),'unexpected version or source')
    graph=(folder/('loader-'+v+'.json')).read_bytes()
    require(digest(graph)==data['graph'],'changed graph')
    linked=json.loads(graph)
    if original:
        files=list((original/'Graph').glob('*/loader-'+v+'.json'))
        require(files,'no cross-check')
        for p in files:
            earlier=json.loads(p.read_bytes())
            for field in ['paths','appkit','appkitRequired','missingPaths','importAudit']:
                require(earlier[field]==linked[field],'independent graph mismatch '+field)
        entries=[]
        for obs in (original/'Preflight').glob('*/preflight.json'):
            entries.extend((it['image'],it['hash']) for it in json.loads(obs.read_bytes())['inputs'] if it['version']==v)
        require([dict(entries)[s] for s in ['Xcode','IDEKit']]==data['before'],'stock input differs')
    require(data['before']==data['after'] and len(set(data['before']))==2 and all(sha(h) for h in data['before']),
            'changed stock image')
    apps=editor/'Orchid-resign.ipa'
    packages=data['packages']
    with zipfile.ZipFile(apps) as z:
        prefix='Payload/Orchid.app/'
        app=plistlib.loads(z.read(prefix+'Info.plist'))
        device=digest(z.read(prefix+'Frameworks/AppKitShim.framework/AppKitShim'))
    require(packages['iphoneos']['archive']==digest(apps.read_bytes()),'different device app')
    sim=[r.split()[0] for r in (editor/'simulator-sha256.txt').read_text().splitlines()
         if r.endswith('/AppKitShim.framework/AppKitShim')]
    require(len(sim)==1 and device!=sim[0],'unexpected framework pair')
    versions=set(data['sdk'].values())
    require(len(versions)==1 and linked['summary']['sdk']=='iPhoneOS'+next(iter(versions))+'.sdk','wrong SDK')
    source=data['launcher']
    require(len(source)==len(set(a['name'] for a in source))==linked['importAudit']['Xcode']['independent'] and
            all(type(a['weak']) is bool and a['provider'] for a in source),'invalid direct name list')
    names=unique(data['names'])
    groups={'Launcher':{a['name'] for a in source if not a['weak']},'Startup-AppKit':unique(linked['appkitRequired'])}
    for owner in ['Xcode','IDEKit']:
        item=data['imports'][owner]
        require(unique(item['strong'])<=unique(item['all'])<=set(linked['appkit']),'invalid AppKit providers')
        groups[owner+'-AppKit']=set(item['strong'])
        require(groups[owner+'-AppKit']<=groups['Startup-AppKit'],'inconsistent strong imports')
    require(('activity' in data)==bool(activity),'missing GUI reference or unintended scopes')
    if activity:
        from active_link import observed
        items,extra,meta=observed(activity)
        marker=f"GUI_LINK_PROVENANCE {meta['run']} {meta['digest']} {len(items)} {meta['imports']}"
        require(data['activity']==meta and log.count(marker)==1 and v=='27.3' and
                groups['Startup-AppKit']<=extra['GUI-Open-AppKit'] and
                [items[p]['sha'] for p in ['MacOS/Xcode','Frameworks/IDEKit.framework/Versions/A/IDEKit']]==data['before'],
                'GUI reference differs')
        groups.update(extra)
    require(set.union(*groups.values())==names and
            {a['name'] for a in source if a['provider']=='AppKit'}==set(data['imports']['Xcode']['all']),
            'unexpected combined reference set')
    require('_OBJC_CLASS_$_IDEApplication' not in groups['Launcher'],'principal class has become a direct import')
    rows=[]
    panel=data['panel']
    observed=panel['observed']
    require('(M4)' in panel['simulator']['device'] and 'iPad Pro' in panel['simulator']['device'],'wrong simulator')
    for sdk,expected in [('iphoneos',device),('iphonesimulator',sim[0])]:
        rec=packages[sdk]
        require(sha(rec['archive']) and rec['framework']==expected and rec['build']==app['CFBundleVersion'],'different adapter')
        exported=read(sdk+'-exports.txt').split()
        require(sorted(exported)==sorted((editor/(sdk+'-exports.txt')).read_text().split()) and
                log.count(f"SIGNED_EDITOR_SHIM {sdk} {rec['build']} {expected} {len(exported)}")==1,'different exported names')
        require(graph_check(linked,set(exported))['version']==v,'different dependency graph')
        outcomes={}
        for flag in ['system','editor']:
            marker=f'BRIDGE_CONTROLS {sdk} {flag} NSLog=1 missing=0 principal=0'
            require(log.count(marker)==1,'absent controls')
            trial=data['results'][sdk][flag]
            ok,fail=unique(trial['bound']),unique(trial['unresolved'])
            require(ok and fail and ok|fail==names and not ok&fail and
                'undefined symbol' in trial['firstError'].lower(),'wrong bound partition')
            left=len(names)
            steps=[]
            for n,step in enumerate(trial['passes']):
                count=step['reportedMissing']
                require(step['requested']==left and 0<=count<left and (count==0)==(n==len(trial['passes'])-1),'bad link sequence')
                steps.append(dict(requested=left,reportedMissing=count))
                left-=count
            require(len(ok)==left and log.count(f'BRIDGE_LINK {sdk} {flag} {len(names)} {len(ok)} {len(fail)} {steps}')==1,
                    'link log mismatch')
            outcomes[flag]=ok
        require((outcomes['system']|set(exported))&names==outcomes['editor'],'unexpected providers')
        mobile=sdk=='iphonesimulator'
        if mobile:
            require(set(observed)==outcomes['editor'] and all(re.fullmatch('[a-zA-Z0-9_.-]+',image) and
                 (image=='AppKitShim' or k in outcomes['system']) for k,image in observed.items()),'runtime binding mismatch')
        for label,wanted in groups.items():
            available=outcomes['editor']&wanted
            rows.append(dict(version=v,scope=label,target=sdk,required=len(wanted),system=len(outcomes['system']&wanted),
                             withEditor=len(available),unresolved=len(wanted-available),
                             runtime=panel['simulator']['platform'] if mobile else '',
                             providers=json.dumps(dict(sorted(Counter(observed[k] for k in available).items()))) if mobile else ''))
    actual=read('panel.log')
    photo=(folder/'panel.png').read_bytes()
    require(log.count(f'RELEASE_BIND_PASS {v} {len(observed)}')==1 and
          'PANEL_CLASS_LOOKUP AppKit=1 principal=0' in actual and 'UNRESOLVED_LINK' not in actual and
          re.findall(r'LINK_PANEL_READY (\d+)',actual)==[str(len(observed))] and len(photo)>10000 and
          photo.startswith(b'\x89PNG\r\n\x1a\n') and min(struct.unpack_from('>II',photo,16))>767,'incomplete address panel')
    print('EDITOR_BRIDGE_LINK_PASS',v,len(observed),'addresses only, no implementation calls')
    for row in rows:print(row)
    return rows
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--editor',type=Path,required=True)
    p.add_argument('--original',type=Path)
    p.add_argument('--activity',type=Path)
    p.add_argument('--csv',type=Path)
    args=p.parse_args()
    rows=inspect(args.folder,args.editor,args.original,args.activity)
    if args.csv:write_csv(args.csv,rows)
