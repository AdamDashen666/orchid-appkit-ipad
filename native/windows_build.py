"""Build self-authored lab iPad applications from sources on Windows.
No system Apple headers, Apple SDKs, personal certificates or simulator are used.
Uses the standard LLVM frontend, Mach-O LLD, and optionally rcodesign ad hoc.
"""
import argparse,hashlib,os,shutil,sys,subprocess,stat,struct,zipfile,plistlib,json
from pathlib import Path
from check_export import check_export
from compare_signing import snapshot,compare
from check_ipa import require
from retag import commands

def run(*args,cwd=None):
    print('+',*(Path(a).name if Path(a).is_absolute() else a for a in map(str,args)),flush=True)
    subprocess.run([str(a) for a in args],check=True,timeout=200,cwd=cwd)

def package(bundle,output):
    with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED) as archive:
        files=sorted((x for x in bundle.rglob('*') if x.is_file()),key=lambda p:(0 if p.name=='Info.plist' else 1,p.name))
        for path in files:
            arc=zipfile.ZipInfo('Payload/'+bundle.name+'/'+path.relative_to(bundle).as_posix())
            arc.compress_type=zipfile.ZIP_DEFLATED
            arc.create_system=3
            arc.external_attr=(0o100755 if path.name==bundle.stem else 0o100644)<<16
            archive.writestr(arc,path.read_bytes())

def object_check(path,platform):
    data=path.read_bytes()
    require(struct.unpack_from('<I',data,12)[0]==1,'expected MH_OBJECT')
    require([struct.unpack_from('<II',data,x+8) for c,x,l in commands(data) if c==0x32]==[(platform,17<<16)],'wrong object platform')
    print('IOS_OBJECT',path.name,len(data),hashlib.sha256(data).hexdigest())

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--clang',type=Path,required=True,help='zig.exe or clang.exe')
    parser.add_argument('--lld',type=Path,required=True,help='rust-lld.exe or ld64.lld.exe')
    parser.add_argument('--swift',type=Path,help='swift-frontend.exe from Swift.org 6.3.2')
    parser.add_argument('--rcodesign',type=Path,help='optional local rcodesign.exe for bundle signing')
    parser.add_argument('--dest',type=Path,default=Path('work/windows-app'))
    parser.add_argument('--edited',type=Path,help='optional Score.swift exported by the CI demonstration')
    parser.add_argument('--simulator',action='store_true',help='produce simulator-only test ZIPs for Mac CI')
    parser.add_argument('--match-editor',action='store_true',help='match the embedded Clang frontend, output name and raw ZIP format')
    parser.add_argument('--modules',type=Path,default=Path('work/oss-swift'))
    args=parser.parse_args()
    if args.match_editor:
        if args.clang.name.lower()!='clang.exe':parser.error('the editor experiment needs the Clang frontend')
        from windows_editor import cc1,package as editor_package
    sim=args.simulator
    platform=7 if sim else 2
    target='sim' if sim else 'device'
    swift_target='iphonesimulator' if sim else 'iphoneos'
    if sim and args.rcodesign:parser.error('Send simulator ZIPs to macOS for normal simulator signing.')
    base=args.dest.resolve()
    base.mkdir(parents=True,exist_ok=True)
    require(not list(base.iterdir()),'use an empty output folder')
    flags=[args.clang]
    if args.clang.stem.lower()=='zig':flags.append('clang')
    sdk=base/'Declarations'
    run(sys.executable,'native/layout.py',sdk,swift_target)
    modules=args.modules.resolve()
    cases=[('OrchardC','Orchard',[Path('native/ScorePortable.c'),Path('native/WindowInteractive.m')])]
    if args.swift:
        run(sys.executable,'native/stdlib.py','--check',modules)
        cases.append(('OrchardSwift','Orchard',[Path('native/ScoreStandard.swift'),Path('native/WindowInteractive.m')]))
        cases.append(('PulseSwift','Pulse',sorted(x for x in Path('native/Pulse').rglob('*') if x.suffix in {'.swift','.c','.m'})))
        if args.edited:cases.append(('Updated','Orchard',[args.edited,Path('native/WindowInteractive.m')]))
    evidence=[]
    for case,product,files in cases:
        folder=base/case
        folder.mkdir()
        bundle=folder/(product+'.app')
        bundle.mkdir()
        binary=bundle/product
        triple='arm64-apple-ios17.0'+('-simulator' if sim else '')
        compiled=[]
        swift=[x for x in files if x.suffix=='.swift']
        if swift:
            obj=folder/'Swift.o'
            run(args.swift,'-c','-target',triple,'-module-name','OrchidApp','-O','-resource-dir',modules,
                '-module-cache-path',folder/'cache','-no-color-diagnostics','-parse-as-library','-o',obj,*swift)
            object_check(obj,platform)
            compiled.append(obj)
        for src in files:
            if src.suffix=='.swift':continue
            obj=folder/(src.stem+'.o')
            if args.match_editor:run(*flags,*cc1(triple,src.resolve(),obj))
            else:run(*flags,'-target',triple,'-ffreestanding','-nostdinc','-O1','-fobjc-runtime=ios-17.0.0','-c',src,'-o',obj)
            object_check(obj,platform)
            compiled.append(obj)
        libs=['-L'+str(sdk/target)]
        if swift:libs+=['-L'+str(modules/swift_target),'-lswiftCore']
        lld=[args.lld.resolve() if args.lld.is_file() else args.lld]
        if 'ld64' not in args.lld.name.lower():lld+=['-flavor','darwin']
        output='Application' if args.match_editor else product
        run(*lld,'-arch','arm64','-platform_version','ios-simulator' if sim else 'ios','17.0','17.0',*compiled,*libs,
            '-lSystem','-lobjc','-lFoundation','-lCoreFoundation','-lUIKit','-o',output,'-adhoc_codesign',cwd=bundle)
        if args.match_editor:
            require(binary.parent==bundle and bundle.resolve().is_relative_to(base) and not binary.exists(),'unexpected product location')
            (bundle/output).rename(binary)
        # The Darwin linker on Windows otherwise uses a full output path as its signature name.
        require(str(base).encode() not in binary.read_bytes(),'unexpected build path inside signed executable')
        info=plistlib.loads((sdk/target/'Child.plist').read_bytes())
        info.update(CFBundleName=product,CFBundleDisplayName=product,CFBundleExecutable=product,
                    CFBundleIdentifier='org.localtest.orchidchild'+('' if product=='Orchard' else '.'+product.lower()))
        (bundle/'Info.plist').write_bytes(plistlib.dumps(info))
        raw=base/(case+('.sim.zip' if sim else '-lld.ipa'))
        if args.match_editor:editor_package(bundle,raw)
        else:package(bundle,raw)
        text=check_export(raw,sim,product)
        data=dict(case=case,product=product,target=triple,raw=hashlib.sha256(raw.read_bytes()).hexdigest(),
                  inputs={path.name:hashlib.sha256(path.read_bytes()).hexdigest() for path in files},text=text)
        if args.match_editor:
            data['clang']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in compiled if p.name!='Swift.o'}
        if args.rcodesign:
            run(args.rcodesign,'sign','--timestamp-url','none','--digest','sha256',bundle)
            final=base/(case+'-resign.ipa')
            package(bundle,final)
            compare(snapshot(raw,editor_export=True),snapshot(final))
            data['archive']=hashlib.sha256(final.read_bytes()).hexdigest()
        evidence.append(data)
        print('LOCAL_IOS_BUILD_PASS',case,target,text)
    (base/'build.json').write_text(json.dumps(evidence,indent=2)+'\n',encoding='utf8')
if __name__=='__main__':main()
