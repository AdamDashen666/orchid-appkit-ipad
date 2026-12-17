"""Build an independent Swift Build framework for the local Orchid editor."""
from pathlib import Path
import hashlib,json,os,plistlib,re,shutil,subprocess,sys,tarfile
sys.path[:0]=[str(Path(k).resolve()) for k in ('host','scripts')]
from install import cli,require,digest
from app_build import notices,scrub_host_rpaths

def configure(source,sample):
    folder=sample/'Studio'
    folder.mkdir()
    for fname in ['StudioPlan.swift','Workbench.swift']:
        shutil.copyfile(source/fname,folder/fname)
    package=sample/'Package.swift'
    src=package.read_text()
    require(src.count('    targets:[')==1 and src.count('    dependencies:[')==1,'unknown manifest')
    src=src.replace('    dependencies:[','''    products:[.library(name:"OrchidPlan",type:.dynamic,targets:["OrchidPlan"])],
    dependencies:[''')
    package.write_text(src.replace('    targets:[','''    targets:[
        .target(name:"OrchidPlan",dependencies:[
            fromCore("SwiftBuild"),fromCore("SWBBuildService"),fromCore("SWBProjectModel")],
            path:"Studio",swiftSettings:[.define("ORCHID_STUDIO"),.swiftLanguageMode(.v5)]),'''))

def build(tag,project,output,license_text):
    from study import call,build_flags
    sdk,platform=('iphoneos','IOS') if tag=='device' else ('iphonesimulator','IOSSIMULATOR')
    sdkversion=cli('xcrun','--sdk',sdk,'--show-sdk-version',timeout=160)
    flags=build_flags(tag)+['-Xlinker','-headerpad_max_install_names']
    backend=os.environ.get('ORCHID_SWB_BACKEND','native-root')
    print('STUDIO_BACKEND',tag,backend,flush=True)
    status=call(tag+'-OrchidPlan',flags+['--product','OrchidPlan'],1900)
    require(status==0,'could not compile the editor build service for '+tag)
    job=(output/(tag+'-OrchidPlan.log')).read_text(errors='replace')
    require('[-Wincompatible-sysroot]' not in job and (backend!='driver' or
        '--build-system native' not in job),'unexpected cross-compilation options')
    folder=Path(subprocess.check_output(flags+['--show-bin-path'],cwd=project,text=True,timeout=210).strip())
    require(folder.is_dir() and project in folder.resolve().parents,'unrecognized product directory')
    root=project.parent/'studio-payload'/sdk
    fw=root/'Frameworks/OrchidPlan.framework'
    fw.mkdir(parents=True)
    binary=fw/'OrchidPlan'
    shutil.copy2(folder/'libOrchidPlan.dylib',binary)
    binary.chmod(0o755)
    for bundle in sorted(folder.glob('SwiftBuild_*.bundle')):
        require(not bundle.is_symlink() and not any(q.is_symlink() for q in bundle.rglob('*')),'unexpected link')
        shutil.copytree(bundle,root/bundle.name)
    specs={p.relative_to(root).as_posix():digest(p) for p in sorted(root.rglob('*.xcspec'))}
    require(len(specs)==132,'incomplete build specs')
    (root/'SwiftBuild-Notices.txt').write_text(license_text,encoding='utf8')
    (fw/'Info.plist').write_bytes(plistlib.dumps(dict(CFBundleIdentifier='org.localtest.orchideditor.orchidplan',
        CFBundleName='OrchidPlan',CFBundleExecutable='OrchidPlan',CFBundlePackageType='FMWK',
        CFBundleVersion='1',CFBundleShortVersionString='1.0',MinimumOSVersion='18.0',
        CFBundleSupportedPlatforms=['iPhoneOS' if tag=='device' else 'iPhoneSimulator'])))
    scrub_host_rpaths(binary)
    cli('xcrun','install_name_tool','-id','@rpath/OrchidPlan.framework/OrchidPlan',binary,timeout=180)
    cli('codesign','--force','-s','-',fw,timeout=180)
    cli('codesign','--verify','--strict',fw,timeout=180)
    arch=cli('xcrun','lipo','-archs',binary,timeout=120)
    versions=cli('xcrun','vtool','-show-build',binary,timeout=140)
    loads=cli('xcrun','otool','-L',binary,timeout=140)
    exports=cli('xcrun','nm','-gUj',binary,timeout=190).splitlines()
    print('STUDIO_METADATA',tag,arch,platform,sdkversion,'objc', '_OBJC_CLASS_$_OrchidPlanService' in exports,flush=True)
    print(versions.replace(str(project.parent),'<work>'),flush=True)
    (output/(tag+'-OrchidPlan.txt')).write_text((versions+'\n'+loads+'\n').replace(str(project.parent),'<work>'))
    require(arch=='arm64' and re.findall(r'^\s*platform (\S+)',versions,re.M)==[platform] and
            re.findall(r'^\s*minos (\S+)',versions,re.M)==['18.0'] and re.findall(r'^\s*sdk (\S+)',versions,re.M)==[sdkversion],
            'incorrect deployment metadata')
    require('_OBJC_CLASS_$_OrchidPlanService' in exports,'missing editor adapter')
    require('@rpath/OrchidPlan.framework/OrchidPlan' in loads and 'AppKit.framework' not in loads and
            all(v.strip().startswith(('/usr/lib/','/System/Library/Frameworks/','@rpath/OrchidPlan.framework/OrchidPlan '))
                for v in loads.splitlines()[1:] if v.strip()),'unexpected dependency')
    result=dict(platform=platform,arch=arch,minimum='18.0',sdk=sdkversion,binary=digest(binary),size=binary.stat().st_size,
                specs=specs,notices=digest(root/'SwiftBuild-Notices.txt'))
    print('STUDIO_SERVICE',tag,arch,platform,sdkversion,result['binary'],len(specs),flush=True)
    return result

def main():
    from study import out,sample,swift,work,rev,prepare
    os.environ['ORCHID_SWB_SCOPE']='studio'
    prepare()
    license_text=notices(rev,swift,sample)
    results={}
    for tag in ['sim','device']:
        results[tag]=build(tag,sample,out,license_text)
        (out/'studio.json').write_text(json.dumps(results,indent=2,sort_keys=True)+'\n')
    require(results['device']['specs']==results['sim']['specs'],'mismatched resources')
    root=work/'studio-payload'
    target=out/'studio.tar.gz'
    with tarfile.open(target,'w:gz',compresslevel=4) as bundle:
        for p in sorted(root.rglob('*')):
            if p.is_dir():continue
            require(not p.is_symlink() and p.resolve().is_relative_to(root.resolve()),'invalid product')
            bundle.add(p,arcname=p.relative_to(root).as_posix(),recursive=False)
    (out/'studio.sha256').write_text(digest(target)+'  studio.tar.gz\n')
    print('STUDIO_FRAMEWORK_PAIR',target.stat().st_size,digest(target),flush=True)

if __name__=='__main__':main()
