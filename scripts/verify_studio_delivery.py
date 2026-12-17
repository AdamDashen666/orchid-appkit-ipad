"""Offline integrity and experiment replay for a complete Orchid Studio distribution.
Use an unmodified extraction, Python 3.10+ and an independently obtained ZIP checksum.
No developer identity is required and this script never submits packages or logs.
"""
from pathlib import Path
import argparse,hashlib,json,os,plistlib,re,shutil,stat,subprocess,sys,tempfile,zipfile

def require(ok,why):
    if not ok:raise ValueError(why)

def digest(p):
    result=hashlib.sha256()
    with p.open('rb') as f:
        for data in iter(lambda:f.read(2**20),b''):result.update(data)
    return result.hexdigest()

def load(p):return json.loads(p.read_bytes())

def verify_manifest(root):
    require(not sys.flags.optimize,'Python -O is not supported')
    manifest=root/'SHA256SUMS.txt'
    require(manifest.is_file() and not manifest.is_symlink(),'missing checksum file')
    expected={}
    for line in manifest.read_text(encoding='utf8').splitlines():
        h,path=line.split('  ',1)
        require(re.fullmatch('[a-f0-9]{64}',h) and not {'','.','..'}&set(path.split('/')) and
            not any(s in path for s in '\\:\0') and path.casefold() not in expected,'bad manifest path')
        expected[path.casefold()]=(path,h)
    seen=set()
    for folder,dirs,files in os.walk(root,followlinks=False):
        for name in dirs+files:
            p=Path(folder)/name
            mode=p.lstat()
            require(not p.is_symlink() and not int(getattr(mode,'st_file_attributes',0))&0x400,'unexpected link')
            if p==manifest or stat.S_ISDIR(mode.st_mode):continue
            rel=p.relative_to(root).as_posix()
            require(stat.S_ISREG(mode.st_mode) and rel.casefold() not in seen and
                    expected.get(rel.casefold())==(rel,digest(p)),'file changed or unexpected '+rel)
            seen.add(rel.casefold())
    require(seen==set(expected) and len(seen)>400,'incomplete distribution')
    print('MANIFEST_PASS',len(seen),flush=True)

def merge(src,out):
    require(src.is_file() and not out.exists(),'missing or duplicated input '+src.name)
    try:os.link(src,out)
    except OSError:shutil.copyfile(src,out)
def overlay(evidence,apps,stage,folder,app):
    dst=stage/folder
    dst.mkdir()
    for p in (evidence/folder).iterdir():
        require(p.is_file(),'unexpected evidence directory '+p.name)
        merge(p,dst/p.name)
    ipa=app+'-resign.ipa'
    merge(apps/ipa,dst/ipa)
    return dst

def check(root,deep=False):
    verify_manifest(root)
    src=root/'Source'
    evidence=root/'Evidence'
    apps=root/'IPA'
    expected={'Orchid','OrchidCheck','OrchidForge','OrchidBuild','MacProbe'}
    require({p.name for p in apps.iterdir()}=={name+'-resign.ipa' for name in expected},'unexpected IPA list')
    def run(script,*args):
        print('CHECK',script,flush=True)
        subprocess.run([sys.executable,'-X','utf8','-B',src/script,*args],cwd=src,check=True)
    run('scripts/verify_inputs.py',root)
    for name in sorted(expected):
        ipa=apps/(name+'-resign.ipa')
        run('scripts/compare_signing.py',ipa)
        with zipfile.ZipFile(ipa) as z:
            info=plistlib.loads(z.read('Payload/'+name+'.app/Info.plist'))
            require(info['CFBundleExecutable']==name and info['CFBundleSupportedPlatforms']==['iPhoneOS'],'wrong device app')
            if name=='Orchid':
                require(int(info['CFBundleVersion'])>=24 and info['MinimumOSVersion']=='18.0','wrong editor')
    with tempfile.TemporaryDirectory(prefix='orchid-review-') as tmp:
        workspace=Path(tmp)
        compare=workspace/'host'
        run('host/verify_continuation.py',evidence/'Xcode',compare)
        listed=evidence/'Xcode/Results'
        require({p.name:digest(p) for p in listed.glob('*.csv')}==
                {p.name:digest(p) for p in compare.glob('*.csv')},'stock observations differ')
        run('host/test_continuation.py',evidence/'Xcode')
        xcode=evidence/'Xcode'
        baseline=xcode/'Graph/50085962425-Closure-xcode-27'
        loads=evidence/'ClosureLoads'
        require(digest(baseline/'closure-27.3.json')=='1ca0322a197e928214c13645d6ed53291d10657d502bf69826d009f945061a13','wrong release reference')
        run('host/verify_load_closure.py',loads,baseline,'--earlier',xcode/'Load/Read-xcode-27','--csv',workspace/'load.csv')
        run('host/test_loader_replay.py',loads,baseline)
        require(digest(workspace/'load.csv')==digest(loads/'load.csv'),'full loader audit changed')
        run('native/swbuild/verify_sdk_matrix.py',evidence/'SDK','--csv',workspace/'sdk.csv')
        require(digest(workspace/'sdk.csv')==digest(evidence/'SDK/results.csv'),'different SDK selection results')
        run('editor/test_studio_input.py')
        mac=overlay(evidence,apps,workspace,'MacProbe','MacProbe')
        require((mac/'marker.txt').read_text().strip()=='APPKIT_WINDOW_READY' and
                'MACPROBE APPKIT_WINDOW_READY' in (mac/'probe.stderr').read_text(encoding='utf8'),'no probe callback')
        run('scripts/windows_replay.py',mac,workspace/'probe')
        build=overlay(evidence,apps,workspace,'SWBuild-app-macos-26','OrchidBuild')
        run('native/swbuild/verify_swbuild.py',build)
        for name in ['macos-15','macos-26','xcode-27']:
            run('host/verify_check.py',evidence/'Diagnostic'/('Check-'+name),'--pair')
            run('launch/verify_files.py',evidence/'Files'/('Files-'+name))
        run('scripts/test_device_report.py')
        run('scripts/test_diagnostic.py',apps/'OrchidCheck-resign.ipa')
        run('scripts/test_entitlements.py')
        editor=overlay(evidence,apps,workspace,'Editor','Orchid')
        forge=overlay(evidence,apps,workspace,'Forge','OrchidForge')
        run('editor/verify.py',editor)
        run('editor/retest.py',editor)
        run('editor/studio_records.py',editor,'--pair','--negative')
        examples=workspace/'examples.zip'
        run('scripts/export_samples.py',editor,examples,'--imports',evidence/'Imports')
        require(digest(examples)==digest(root/'Orchid-Examples.zip'),'different external samples')
        if (editor/'component-reference.json').is_file():
            run('scripts/test_components.py',editor)
        for name in ['macos-26','xcode-27']:
            folder=evidence/'Messages'/('Messages-'+name)
            run('host/verify_messages.py',folder,'--editor',editor,'--original',xcode,'--csv',workspace/'methods.csv')
            require(digest(workspace/'methods.csv')==digest(folder/'messages.csv'),'method table mismatch')
        bindings=evidence/'Bindings'
        run('host/verify_studio_link.py',bindings,'--editor',editor,'--original',xcode,'--csv',workspace/'bindings.csv')
        require(digest(workspace/'bindings.csv')==digest(bindings/'results.csv'),'different link results')
        run('native/engine_inspect.py',editor/'Orchid-resign.ipa',forge/'OrchidForge-resign.ipa','--report',workspace/'engines.json')
        target=load(workspace/'engines.json')
        for folder,name in [(editor,'Orchid'),(forge,'OrchidForge')]:
            ipa=name+'-resign.ipa'
            actual=target[ipa]
            old=load(folder/'source-compiler.json')['source-engine.zip']
            require(actual==load(folder/'packaged-compiler.json')[ipa] and
                all(actual[k]==old[k] for k in ['text','textBytes','abi']),'compiler code not matched')
            require((folder/'engine-source.txt').read_text().split()[1]==old['sha256'],'compiler origin')
        run('native/swbuild/verify_forge.py',forge,'--editor',editor,*(['--emulate'] if deep else []))
        for version in ['18.5','27.2']:
            run('editor/retest.py',evidence/('Retest-'+version),editor)
        handoffs=sorted((evidence/'Imports').glob('Import-*'))
        require({p.name for p in handoffs}=={'Import-macos-15','Import-macos-26','Import-xcode-27'},'external import tests incomplete')
        for folder in handoffs:
            run('editor/handoff/verify_handoff.py',folder,editor,*(['--emulate'] if deep else []))
        if deep:
            run('scripts/windows_replay.py',editor,workspace/'editor-replay','--editor')
            run('scripts/test_signing.py',editor/'Orchid-resign.ipa')
            run('scripts/test_profile.py',editor)
            run('native/arm64_math.py',editor)
            subprocess.run(['node',src/'editor/compiler/replay.mjs',editor,digest(editor/'TrailStats-01.wasm')],check=True)
    print('OFFLINE_REVIEW_PASS',('extended' if deep else 'standard'),
          'Original Xcode runs only observed on Mac. Physical iPad and personal signing untested.')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path,nargs='?',default=Path(__file__).resolve().parents[2])
    p.add_argument('--deep',action='store_true',help='Also use Node.js, OpenSSL and Unicorn, and temporary storage for replays')
    opts=p.parse_args()
    check(opts.root.resolve(),opts.deep)
