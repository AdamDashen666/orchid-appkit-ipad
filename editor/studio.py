"""Verify the independently built, pinned Swift Build pair before inclusion in an editor."""
from pathlib import Path,PurePosixPath
import hashlib,sys,subprocess,json,shutil,re,plistlib,tarfile
sys.path.insert(0,str(Path('native/swbuild').resolve()))
from verify_swbuild import REV,PINS,digest
from check_ipa import require

# SwiftPM's newer build system seals its own resource-only bundles for
# Simulator. Never take a signature as permission to include an executable.
SEALS={'CodeDirectory':4096,'CodeRequirements':4096,'CodeResources':512*1024,'CodeSignature':0}
def resource_file(p,n):
    if not re.fullmatch(r'SwiftBuild_[a-zA-Z0-9_]+\.bundle',p.parts[1]):return False
    if '_CodeSignature' in p.parts:
        return (p.parts[0]=='iphonesimulator' and len(p.parts)==4 and p.parts[2]=='_CodeSignature' and
                p.name in SEALS and 0<=n<=SEALS[p.name] and (n==0)==(p.name=='CodeSignature'))
    return p.suffix in ('.strings','.plist','.xcspec','.xcbuildrules')

def receive(package,expected,target):
    require(re.fullmatch('[a-f0-9]{64}',expected) and digest(package.read_bytes())==expected,'unexpected build service archive')
    require(not target.exists(),'refusing to mix two build service archives')
    with tarfile.open(package,'r:gz') as archive:
        files=archive.getmembers()
        require(len(files)<700 and sum(f.size for f in files)<270*2**20,'package limit')
        seen=set()
        for f in files:
            p=PurePosixPath(f.name)
            require(f.isfile() and 2<=len(p.parts)<=6 and f.name==p.as_posix() and
                    not set(p.parts)&{'.','..',''} and '\\' not in f.name and ':' not in f.name and
                    p.parts[0] in ['iphoneos','iphonesimulator'] and p.as_posix().casefold() not in seen,'invalid package path')
            seen.add(f.name.casefold())
            rel=PurePosixPath(*p.parts[1:])
            allowed=['Frameworks/OrchidPlan.framework/OrchidPlan','Frameworks/OrchidPlan.framework/Info.plist',
                     'Frameworks/OrchidPlan.framework/_CodeSignature/CodeResources','SwiftBuild-Notices.txt']
            resource=resource_file(p,f.size)
            require(rel.as_posix() in allowed or resource,'unrecognized service file '+str(rel))
            path=target.joinpath(*p.parts)
            require(target.resolve() in path.resolve().parents and not path.exists(),'invalid workspace')
            path.parent.mkdir(exist_ok=True,parents=True)
            with archive.extractfile(f) as src,path.open('xb') as dst:shutil.copyfileobj(src,dst)
            path.chmod(0o755 if rel.name=='OrchidPlan' else 0o644)

def check(root,meta,device):
    expected=meta['device' if device else 'sim']
    sdk='iPhoneOS' if device else 'iPhoneSimulator'
    fw=root/'Frameworks/OrchidPlan.framework'
    require(expected['arch']=='arm64' and expected['platform']==('IOS' if device else 'IOSSIMULATOR'),'incorrect target')
    require(expected['binary']==digest((fw/'OrchidPlan').read_bytes()),'wrong framework code')
    info=plistlib.loads((fw/'Info.plist').read_bytes())
    require(info['CFBundleSupportedPlatforms']==[sdk] and info['MinimumOSVersion']=='18.0' and
            info['CFBundleExecutable']=='OrchidPlan' and info['CFBundlePackageType']=='FMWK','wrong service info')
    require(digest((root/'SwiftBuild-Notices.txt').read_bytes())==expected['notices'] and
            REV in (root/'SwiftBuild-Notices.txt').read_text(encoding='utf8'),'missing dependency notice')
    require(len(expected['specs'])==132 and expected['specs']=={p.relative_to(root).as_posix():digest(p.read_bytes()) for p in root.rglob('*.xcspec')},'changed specs')
    resources=sorted(root.glob('SwiftBuild_*.bundle'))
    require(len(resources)==8,'unexpected resource bundle count')
    sealed=0
    for entry in resources:
        require('CFBundleExecutable' not in plistlib.loads((entry/'Info.plist').read_bytes()),'executable in data bundle')
        seal=entry/'_CodeSignature'
        if seal.exists():
            require(not device and {s.name for s in seal.iterdir()}==set(SEALS),'incomplete resource seal')
            subprocess.run(['codesign','--verify','--strict',entry],check=True)
            sealed+=1
    require(sealed in (0,len(resources)),'inconsistent resource signing')
    print('STUDIO_BUNDLES',sdk,len(resources),sealed)
    subprocess.run(['codesign','--verify','--strict',fw],check=True)
    print('STUDIO_PACKAGE_CHECK',sdk,expected['binary'],len(expected['specs']))

def main():
    run,expected=sys.argv[1:]
    require(re.fullmatch('[0-9]+',run),'invalid workflow')
    bundle=Path('work/studio-input')
    root=Path('work/studio')
    meta=json.loads((bundle/'studio.json').read_bytes())
    lock=json.loads((bundle/'Package.resolved').read_bytes())
    require(digest(json.dumps(lock['pins'],sort_keys=True).encode())==PINS,'pinned packages changed')
    require(REV in (bundle/'host.txt').read_text(),'wrong Swift Build source')
    receive(bundle/'studio.tar.gz',expected,root)
    for sdk in ('iphoneos','iphonesimulator'):check(root/sdk,meta,sdk=='iphoneos')
    require(meta['device']['specs']==meta['sim']['specs'],'different resource bundles')
    for name in ['studio.json','Package.resolved','host.txt','studio.log','device-OrchidPlan.txt','sim-OrchidPlan.txt']:
        shutil.copyfile(bundle/name,Path('out')/('service-'+name))
    (Path('out')/'service-source.txt').write_text(run+' '+expected+'\n')
if __name__=='__main__':main()
