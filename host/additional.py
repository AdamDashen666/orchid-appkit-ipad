"""Compare six mapped optional libraries on the installed 27.3 Mac and a Simulator.
No embedded code is copied or changed. The simulator reader receives no custom rpaths.
"""
from pathlib import Path
import json,hashlib,os,plistlib,re
from preflight import cli,require,sha
from sdk_types import app_version,newest
from loader import slice_arch,imports,tool
from load_closure import measure
from principal import main as register
from verify_frameworks import validate

MAIN='156341b0abe3a7d44c151ca560d5ba1eec692fad6024b0074c56258ef49d7f89'
IDE='8ddcbd6b75a4e565884fdbf6db9e0d9de9bcd31d92648db2fb8614f85aa73d03'
IMAGE_SET='83011e1923b3037974bdddb8e1a344bc8cfd86b64ced404637cceda72f037c02'
NAMES=['DVTNFASupport','DTDeviceServices','DebugSymbolsDT','ManagedBackgroundAssetsXcodeSupport','RecountDT','ResultDataPublisher']
def relative(name):
    parent='Frameworks' if name==NAMES[0] else 'SharedFrameworks'
    return f'{parent}/{name}.framework/Versions/A/{name}'
def identity(files):
    return hashlib.sha256('\n'.join(sorted(files)).encode()).hexdigest()

def main():
    require(os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and os.environ['HOST_PROFILE']=='xcode-27'
            and cli('uname','-m')=='arm64','hosted ARM Mac only')
    app=newest()
    root=app/'Contents'
    require(app.parent==Path('/Applications') and re.fullmatch(r'Xcode[A-Za-z0-9_.+-]*\.app',app.name) and
            app_version(app)=='27.3' and root.resolve()==root and
            plistlib.loads((root/'Info.plist').read_bytes())['CFBundleIdentifier']=='com.apple.dt.Xcode','unknown app')
    paths=[root/relative(n) for n in NAMES]
    initial=[root/'MacOS/Xcode',root/'Frameworks/IDEKit.framework/Versions/A/IDEKit']+paths
    require(all(p.is_file() and p.resolve(strict=True)==p for p in initial),'unknown file')
    before=[sha(p) for p in initial]
    require(before[:2]==[MAIN,IDE],'different original host')
    register()
    record=json.loads(Path('out/principal.json').read_bytes())['entries']['27.3']
    for prefix in ['base','paired']:
        state=record[prefix]['states'][-1]
        files=set(state['images'])
        require(state['sameClass'] and state['sameImage'] and len(files)==84 and identity(files)==IMAGE_SET and
                all(relative(n) in files for n in NAMES),'different actual Mac set')
    rows=[]
    for p in paths:
        arch=slice_arch(p)
        entries=list(imports(tool('nm','-arch',arch,'-um',p)))
        strong=sorted({s for owner,s,weak in entries if owner=='AppKit' and not weak})
        rows.append(dict(path=str(p.relative_to(root)),arch=arch,sha=sha(p),appkit=strong))
        print('OPTIONAL_MAC',p.name,arch,len(strong),sha(p),flush=True)
    require(before==[sha(p) for p in initial],'changed Mac inputs')
    meta=dict(setSHA=IMAGE_SET,images=rows)
    Path('out/extra.json').write_text(json.dumps(meta,indent=2,sort_keys=True)+'\n')
    measure(root,paths,IMAGE_SET)
    data=json.loads(Path('out/read.json').read_bytes())
    results=validate(data,libraries=NAMES)[3:]
    require(before==[sha(p) for p in initial] and [r['sha256']for r in results]==before[2:],'changed original files')
    print('EXTRA_SWEEP_COMPLETE',len(results),flush=True)
if __name__=='__main__':main()
