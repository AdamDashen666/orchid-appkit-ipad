"""Use a pinned Mac GUI observation for link tests and nine in-place framework checks.

The input is metadata from our clean Mac session. Do not resolve app paths from
untrusted input. No IDE implementation, header, binary or symbol address is saved.
"""
import hashlib,json,os,re
from pathlib import Path

REFERENCE='37404e468b7d8fc25ead0aeb8273bd10a2f2dc6e30f3ba5c677036314697430d'
CONTROL='50138816740'
FRAMEWORKS=['SourceEditor','XcodeCloudKit','AssetCatalogKit','TestResultsUI','Xcode3UI',
            'DVTProductsUI','DVTSourceEditor','SimulatorKit','DebugHierarchyFoundation']

def check(ok,reason):
    if not ok:raise ValueError(reason)

def relative(name):
    prefix='Frameworks' if name in ('AssetCatalogKit','Xcode3UI') else 'SharedFrameworks'
    return f'{prefix}/{name}.framework/Versions/A/{name}'

def observed(file):
    raw=Path(file).read_bytes()
    check(hashlib.sha256(raw).hexdigest()==REFERENCE,'different activity record')
    data=json.loads(raw)
    stages=[frame['images'] for frame in data['frames']]
    check(data['version']=='27.3' and len(stages)==4 and stages[0]==stages[1]==stages[2]
          and len(stages[0])==366 and len(stages[3])==372 and set(stages[0])<set(stages[3]),'different frames')
    items={p:data['entries'][p] for p in stages[3]}
    check(all(re.fullmatch(r'[a-zA-Z0-9_./+ @()-]+',p) and
              not set(p.split('/'))&{'','.','..'} for p in items),'bad relative name')
    def symbols(paths):return {s for path in paths for s in items[path]['appkit']}
    groups={'GUI-Open-AppKit':symbols(stages[0]),'GUI-Build-AppKit':symbols(stages[3])}
    groups['SourceEditor-AppKit']=symbols([relative('SourceEditor')])
    groups['IDESourceEditor-AppKit']=symbols(['PlugIns/IDESourceEditor.framework/Versions/A/IDESourceEditor'])
    groups['InterfaceBuilder-AppKit']=symbols([p for p in items if Path(p).name=='IDEInterfaceBuilderCocoaIntegration'])
    check([len(g) for g in groups.values()]==[1026,1027,226,70,376] and
          all(g<=groups['GUI-Build-AppKit'] for g in groups.values()),'wrong GUI symbol lists')
    meta=dict(run=CONTROL,digest=REFERENCE,images=len(items),imports=len(groups['GUI-Build-AppKit']))
    return items,groups,meta

def compare(app,file):
    from loader import imports,tool
    from mac_usage import selected
    from preflight import sha
    from sdk_types import app_version
    items,groups,meta=observed(file)
    root=app/'Contents'
    check(os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and os.environ.get('GITHUB_ACTIONS')=='true'
          and app.parent==Path('/Applications') and re.fullmatch(r'Xcode[A-Za-z0-9_.+-]*\.app',app.name)
          and app_version(app)=='27.3' and root.resolve()==root,'unknown runner or app')
    for name,item in items.items():
        p=root/name
        check(p.resolve(strict=True)==p and p.is_file() and sha(p)==item['sha'],'different input '+name)
        row=selected(p)
        check(row and row=={k:v for k,v in item.items() if k not in ('sha','appkit')},'different header')
        values=imports(tool('nm','-arch',row['arch'],'-um',p))
        strong=sorted({s for provider,s,weak in values if provider=='AppKit' and not weak})
        check(strong==item['appkit'],'different imports '+name)
    print('GUI_LINK_PROVENANCE',CONTROL,REFERENCE,len(items),meta['imports'],flush=True)
    return groups,meta

def validate_files(folder,file):
    from verify_frameworks import validate
    items,_,_=observed(file)
    data=json.loads((folder/'read.json').read_bytes())
    log=(folder/'read.log').read_text(encoding='utf8').splitlines()
    launcher=items['MacOS/Xcode']['sha']
    check(data['reference']==REFERENCE and data['originals']=={'27.3':{'sha':launcher,'after':launcher}},
          'wrong activity or launcher')
    rows=validate(data,log=log,libraries=FRAMEWORKS)[3:]
    check(len(rows)==len(FRAMEWORKS) and [r['image'] for r in rows]==FRAMEWORKS and
          all(r['sha256']==items[relative(r['image'])]['sha'] for r in rows),'framework inputs changed')
    return rows

def measure_gui(file):
    from preflight import sha,cli
    from sdk_types import newest,app_version
    from load_closure import measure
    app=newest()
    root=app/'Contents'
    check(os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and os.environ.get('GITHUB_ACTIONS')=='true'
          and cli('uname','-m')=='arm64' and app.parent==Path('/Applications')
          and re.fullmatch(r'Xcode[A-Za-z0-9_.+-]*\.app',app.name)
          and app_version(app)=='27.3' and root.resolve()==root,'unknown runner or app')
    items,_,_=observed(file)
    paths=[root/relative(name) for name in FRAMEWORKS]
    for p in [root/'MacOS/Xcode',*paths]:
        row=items[str(p.relative_to(root))]
        check(p.is_file() and p.resolve(strict=True)==p and sha(p)==row['sha']
              and (p.name=='Xcode' or row['filetype']==6),'not a pinned regular framework')
    measure(root,paths,REFERENCE)

if __name__=='__main__':measure_gui(Path('work/activity/activity.json'))
