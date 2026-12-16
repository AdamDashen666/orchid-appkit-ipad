"""Build the small UIKit-only diagnostic and run a missing-framework control."""
from pathlib import Path
from install import cli, run, require, create, query_container
from verify_check import pair
from install_test import install_own
import json, plistlib, shutil, subprocess, sys

work=Path('work').resolve()
out=Path('out').resolve()
appID='org.localtest.orchidcheck'
appName='OrchidCheck'

def build(sim=False,missing=False):
    require(not missing or sim,'only the pair can be built for a device')
    sdk='iphonesimulator' if sim else 'iphoneos'
    target='arm64-apple-ios17.0'+('-simulator' if sim else '')
    prefix=('xcrun','--sdk',sdk,'clang','-target',target,'-O2','-Wall','-Wextra','-Werror','-Wno-unused-parameter')
    name='omitted' if missing else 'loaded' if sim else 'device'
    base=work/name
    root=base/'Payload'/(appName+'.app')
    root.mkdir(parents=True,exist_ok=False)
    bid=appID+('.missing' if missing else '')
    shared=dict(CFBundleVersion='1',CFBundleShortVersionString='1.0',MinimumOSVersion='17.0',
                CFBundleSupportedPlatforms=['iPhoneSimulator' if sim else 'iPhoneOS'])
    for key,factor in [('OrchidOne',7),('OrchidTwo',9)]:
        if missing and key=='OrchidTwo':continue
        fw=root/'Frameworks'/(key+'.framework')
        fw.mkdir(parents=True)
        ident='@rpath/'+fw.name+'/'+key
        cli(*prefix,'-dynamiclib','-install_name',ident,'-DORCHID_FACTOR='+str(factor),
            'host/Witness.c','-o',fw/key,timeout=120)
        (fw/'Info.plist').write_bytes(plistlib.dumps(dict(shared,CFBundleIdentifier=bid+'.'+key.lower(),
                CFBundlePackageType='FMWK',CFBundleExecutable=key,CFBundleName=key)))
        cli('codesign','--force','--sign','-',fw)
        cli('codesign','--verify','--strict',fw)
        require(cli('otool','-D',fw/key).splitlines()[-1].strip()==ident,'wrong install name')
    scenes={'UIWindowSceneSessionRoleApplication':[dict(UISceneConfigurationName='Main',UISceneDelegateClassName='CheckScene')]}
    rotations=['UIInterfaceOrientation'+s for s in ('Portrait','PortraitUpsideDown','LandscapeLeft','LandscapeRight')]
    plist=dict(shared,CFBundleName=appName,CFBundleExecutable=appName,CFBundleIdentifier=bid,
               CFBundlePackageType='APPL',CFBundleDisplayName='Orchid Check'+(' Control' if missing else ''),
               LSRequiresIPhoneOS=True,UIDeviceFamily=[2],UIFileSharingEnabled=True,
               LSSupportsOpeningDocumentsInPlace=True,UILaunchScreen={},UISupportedInterfaceOrientations=rotations,
               UIApplicationSceneManifest=dict(UIApplicationSupportsMultipleScenes=False,UISceneConfigurations=scenes))
    (root/'Info.plist').write_bytes(plistlib.dumps(plist))
    cli(*prefix,'-fobjc-arc','host/LocalCheck.m','-framework','UIKit','-framework','Foundation',
        '-Wl,-rpath,@executable_path/Frameworks','-o',root/appName,timeout=180)
    cli('codesign','--force','--sign','-',root)
    cli('codesign','--verify','--deep','--strict',root)
    loads=cli('otool','-L',root/appName)
    require(all(s not in loads for s in ('OrchidOne','OrchidTwo','AppKit.framework','IDEKit.framework')),'unexpected link')
    (out/(name+'-links.txt')).write_text(loads.replace(str(work),'<work>')+'\n')
    if not sim:
        ipa=out/'OrchidCheck-resign.ipa'
        require(not ipa.exists(),'refusing an existing IPA')
        subprocess.run(['zip','-qry',ipa,'Payload'],cwd=base,check=True)
        subprocess.run([sys.executable,'scripts/check_ipa.py',ipa],check=True)
        subprocess.run([sys.executable,'scripts/compare_signing.py',ipa],check=True)
    print('CHECK_BUILD',name,sdk,bid,flush=True)
    return root,bid,name

def inspect_ui(device,fixtures):
    project=Path('editor/project.rb').read_text()
    require(project.count('../editor/EditorUI.swift')==1,'unexpected project template')
    (work/'Check.rb').write_text(project.replace('../editor/EditorUI.swift','../host/CheckUI.swift'))
    cli('ruby',work/'Check.rb')
    result=work/'Check.xcresult'
    with (out/'ui.log').open('wb') as stream:
        rc=subprocess.run(['xcodebuild','test','-project',work/'EditorChecks.xcodeproj','-scheme','EditorChecks',
                '-destination','platform=iOS Simulator,id='+device,'-derivedDataPath',work/'Derived',
                '-parallel-testing-enabled','NO','-only-testing:OrchidUITests/CheckUI','-resultBundlePath',result],
                stdout=stream,stderr=subprocess.STDOUT,timeout=780).returncode
    print('\n'.join((out/'ui.log').read_text(errors='replace').splitlines()[-32:]))
    files=work/'attachments'
    run('xcrun','xcresulttool','export','attachments','--path',result,'--output-path',files)
    if (files/'manifest.json').exists():
        for case in json.loads((files/'manifest.json').read_bytes()):
            for item in case.get('attachments',[]):
                for name in ['Witness-omitted','Witness-loaded']:
                    if name in item.get('suggestedHumanReadableName',''):
                        src=(files/item['exportedFileName']).resolve()
                        require(src.parent==files.resolve(),'invalid attachment')
                        shutil.copyfile(src,out/(name+'.png'))
    for _,bid,name in fixtures:
        raw,info=query_container(device,bid,'data')
        require(info['status']==0,'no container')
        base=Path(raw.stdout.strip()).resolve()
        require(device.casefold() in str(base).casefold(),'unexpected container')
        source=base/'Documents/Orchid-check.json'
        if source.exists() and source.resolve().parent==base/'Documents' and source.stat().st_size<=8192:
            shutil.copyfile(source,out/(name+'.json'))
    require(rc==0,'UI test failed')
    pair(out)

def main():
    for p in (work,out):p.mkdir(exist_ok=True)
    require(cli('uname','-m')=='arm64','ARM64 Mac required')
    (out/'host.txt').write_text(cli('xcodebuild','-version',timeout=180)+'\n')
    build()
    fixtures=[build(True,True),build(True)]
    device,info=create()
    try:
        (out/'selected.json').write_text(json.dumps(info,indent=2)+'\n')
        cli('xcrun','simctl','bootstatus',device,'-b',timeout=440)
        for app,_,_ in fixtures:install_own(device,app)
        inspect_ui(device,fixtures)
    finally:
        run('xcrun','simctl','shutdown',device)
        run('xcrun','simctl','delete',device)
if __name__=='__main__':main()
