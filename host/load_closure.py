"""Read-only in-place loader check for the pinned 27.3 startup graph.
Never load the launcher, private plugins, or any paths outside the original bundle.
"""
from pathlib import Path
import json,os,plistlib,re
from install import cli, require
from preflight import WORK, sha, sdk_build
from sdk_types import app_version, newest
from verify_frameworks import CONTROLS
from verify_load_closure import VERSION, LAUNCHER, reference
from read_frameworks import exercise

def main():
    require(os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and cli('uname','-m')=='arm64','hosted ARM Mac only')
    _,launcher,targets=reference(WORK/'reference', os.environ['CLOSURE_DIGEST'])
    app=newest()
    root=app/'Contents'
    require(app.parent==Path('/Applications') and re.fullmatch(r'Xcode[A-Za-z0-9_.+-]*\.app',app.name) and
            app_version(app)==VERSION and root.resolve()==root and
            plistlib.loads((root/'Info.plist').read_bytes())['CFBundleIdentifier']=='com.apple.dt.Xcode','unknown app')
    require((root/LAUNCHER).resolve(strict=True)==root/LAUNCHER and sha(root/LAUNCHER)==launcher,'different launcher')
    paths=[]
    for record in targets.values():
        path=root/record['key']
        require(path.resolve(strict=True)==path and path.is_file() and sha(path)==record['hash'],'different library '+path.name)
        paths.append(path)
    measure(root,paths,os.environ['CLOSURE_DIGEST'])

def measure(root,paths,reference_digest):
    header='NSSet *allowedImages=[NSSet setWithArray:@['+','.join('@'+json.dumps(str(p)) for p in paths)+']];\n'
    (WORK/'ClosureFiles.h').write_text(header)
    sdk_build('mac','macosx','arm64-apple-macos14.0')
    sdk_build('sim','iphonesimulator','arm64-apple-ios17.0-simulator')
    probe=WORK/'FrameworkOpen'
    cli('xcrun','--sdk','iphonesimulator','clang','-target','arm64-apple-ios17.0-simulator',
        '-DORCHID_CLOSURE_FILES=1','-I',WORK,'-fobjc-arc','host/FrameworkOpen.m',
        '-framework','Foundation','-o',probe,timeout=180)
    cli('codesign','--verify','--strict',probe)
    require('IOSSIMULATOR' in cli('xcrun','vtool','-show-build',probe),'wrong platform')
    samples=[('control',WORK/name) for name in CONTROLS]+[(VERSION,p) for p in paths]
    exercise(samples,{VERSION:root/LAUNCHER},probe,[p.name for p in paths],reference_digest)
if __name__=='__main__':main()
