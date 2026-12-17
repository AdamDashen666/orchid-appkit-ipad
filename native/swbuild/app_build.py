"""Assemble only the open-source build engine and a UIKit client in the bundle."""
from pathlib import Path
import hashlib, json, os, plistlib, re, shutil, subprocess, sys
from install import cli, run, require, create, query_container, digest
from install_test import install_own

exe='OrchidBuild'
bid='org.localtest.orchidbuild'
def notices(rev,swift,sample):
    sources=[('swift-build',rev,'https://github.com/swiftlang/swift-build',swift)]
    for pin in json.loads((sample/'Package.resolved').read_bytes())['pins']:
        sources.append((pin['identity'],pin['state']['revision'],pin['location'],sample/'.build/checkouts'/pin['identity']))
    blobs=['Orchid Build • components from open-source distributions. Compiled from the revisions listed below.']
    for name,sha,url,folder in sources:
        require(cli('git','-C',folder,'rev-parse','HEAD')==sha,'dependency checkout changed: '+name)
        files=[p for p in folder.iterdir() if p.is_file() and p.name.lower().startswith(('license','licence','notice','copying','copyright'))]
        # Some dependencies use a Licenses/ directory.
        for p in folder.iterdir():
            if p.is_dir() and p.name.lower() in ('licenses','license'):
                files+=[f for f in p.rglob('*') if f.is_file() and not f.name.startswith('.')]
        print('SWB_LICENSE',name,sha,len(files),flush=True)
        require(files,'license not found: '+name)
        blobs.append(f'Component {name}\n{url}\nRevision {sha}')
        for f in sorted(files):
            require(f.resolve().is_relative_to(folder.resolve()) and f.stat().st_size<500000,'unexpected notice')
            blobs.extend([f.relative_to(folder).as_posix(),f.read_text(encoding='utf8')])
    return '\n\n'.join(blobs)+'\n'

def scrub_host_rpaths(binary):
    """Remove only absolute build-host search paths emitted by SwiftPM.
    Keep @rpath and system paths. Refuse unexpected host roots so the
    packaging check remains strict.
    """
    text=cli("xcrun","otool","-l",binary)
    paths=[]
    for line in text.splitlines():
        value=line.strip()
        if value.startswith("path ") and " (" in value:
            value=value[5:].split(" (",1)[0]
            if value.startswith(("/Users/","/Applications/")):
                paths.append(value)
            elif value.startswith("@") or value.startswith(("/System/","/usr/")):
                continue
            else:
                raise RuntimeError("unexpected LC_RPATH "+value)
    for value in dict.fromkeys(paths):
        cli("install_name_tool","-delete_rpath",value,binary)
    if paths:
        print("REMOVED_HOST_RPATHS",len(paths),flush=True)

def package(binary,tag,out,work,license_text,forge=False):
    exe='OrchidForge' if forge else 'OrchidBuild'
    bid='org.localtest.'+exe.lower()
    device=tag=='device'
    base=work/('kit-'+tag)
    app=base/'Payload'/(exe+'.app')
    app.mkdir(parents=True)
    shutil.copyfile(binary,app/exe)
    (app/exe).chmod(0o755)
    for bundle in sorted(binary.parent.glob('SwiftBuild_*.bundle')):
        require(not bundle.is_symlink() and not any(x.is_symlink() for x in bundle.rglob('*')),'unexpected resource symlink')
        shutil.copytree(bundle,app/bundle.name)
    specs=list(app.rglob('*.xcspec'))
    require(len(specs)==132,'unexpected open-source specs inventory '+str(len(specs)))
    (app/'Notices.txt').write_text(license_text,encoding='utf8')
    if forge:
        from forge_build import add_engine
        add_engine(app,tag,out)
    scenes={'UIWindowSceneSessionRoleApplication':[dict(UISceneConfigurationName='Orchid',UISceneDelegateClassName=exe+'Scene')]}
    info=dict(CFBundleIdentifier=bid,CFBundleName=exe,CFBundleDisplayName='Orchid Forge' if forge else 'Orchid Build',
        CFBundleExecutable=exe,CFBundleVersion='2' if forge else '1',CFBundleShortVersionString='0.1.1' if forge else '0.1.0',MinimumOSVersion='18.0',
        CFBundleSupportedPlatforms=['iPhoneOS' if device else 'iPhoneSimulator'],
        LSRequiresIPhoneOS=True,UIDeviceFamily=[2],CFBundlePackageType='APPL',UIFileSharingEnabled=True,
        LSSupportsOpeningDocumentsInPlace=True,UILaunchScreen={},
        UISupportedInterfaceOrientations=['UIInterfaceOrientation'+s for s in ('Portrait','PortraitUpsideDown','LandscapeLeft','LandscapeRight')],
        UIApplicationSceneManifest=dict(UIApplicationSupportsMultipleScenes=False,UISceneConfigurations=scenes))
    (app/'Info.plist').write_bytes(plistlib.dumps(info))
    scrub_host_rpaths(app/exe)
    cli('codesign','--force','--sign','-',app)
    cli('codesign','--verify','--deep','--strict',app)
    arch=cli('xcrun','lipo','-archs',app/exe)
    require(arch=='arm64','incorrect architecture')
    loads=cli('xcrun','otool','-L',app/exe)
    require('UIKit.framework/UIKit' in loads and 'AppKit.framework' not in loads,'wrong UI libraries')
    metadata={'arch':arch,'tag':tag,'specs':{f.relative_to(app).as_posix():digest(f) for f in sorted(specs)},
              'binary':digest(app/exe),'resources':digest(app/'Notices.txt')}
    if device:
        path=out/(exe+'-resign.ipa')
        require(not path.exists(),'IPA already exists')
        subprocess.run(['zip','-qry',path,'Payload'],cwd=base,check=True)
        metadata.update(ipa=digest(path),size=path.stat().st_size)
    (out/(tag+'-bundle.json')).write_text(json.dumps(metadata,indent=2,sort_keys=True)+'\n')
    print('SWB_APP_PACKED',tag,arch,len(specs),metadata['binary'],flush=True)
    if device:subprocess.run([sys.executable,'scripts/check_ipa.py',path],check=True)
    return app

def exercise(app,source,out,work):
    device,selection=create()
    (out/'selected.json').write_text(json.dumps(selection,indent=2)+'\n')
    try:
        cli('xcrun','simctl','bootstatus',device,'-b',timeout=540)
        install_own(device,app)
        template=Path('editor/project.rb').read_text()
        require(template.count('../editor/EditorUI.swift')==1,'XCTest project')
        (work/'Build.rb').write_text(template.replace('../editor/EditorUI.swift','../native/swbuild/BuildUI.swift'))
        cli('ruby',work/'Build.rb')
        result=work/'Build.xcresult'
        log=out/'ui.log'
        with log.open('wb') as stream:
            rc=subprocess.run(['xcodebuild','test','-project',work/'EditorChecks.xcodeproj','-scheme','EditorChecks',
                    '-destination','platform=iOS Simulator,id='+device,'-derivedDataPath',work/'Derived',
                    '-parallel-testing-enabled','NO','-only-testing:OrchidUITests/BuildUI','-resultBundlePath',result],
                    stdout=stream,stderr=subprocess.STDOUT,timeout=960).returncode
        lines=log.read_text(errors='replace').splitlines()
        print('\n'.join([s[:360] for s in lines if 'error:' in s][:12]+lines[-26:]))
        data=run('xcrun','simctl','spawn',device,'log','show','--style','compact','--last','15m','--predicate',
                'process == "OrchidBuild" AND eventMessage BEGINSWITH "ORCHID_SWB"',timeout=130)
        (out/'events.log').write_text(data.stdout)
        print(data.stdout[-1700:])
        attachments=work/'attachments'
        run('xcrun','xcresulttool','export','attachments','--path',result,'--output-path',attachments,timeout=140)
        manifest=attachments/'manifest.json'
        if manifest.is_file():
            for case in json.loads(manifest.read_bytes()):
                for item in case.get('attachments',[]):
                    for i in [1,2]:
                        key='BuildRun-'+str(i)
                        if key in item.get('suggestedHumanReadableName',''):
                            path=(attachments/item['exportedFileName']).resolve()
                            require(path.parent==attachments.resolve(),'invalid screenshot')
                            shutil.copyfile(path,out/(key+'.png'))
        raw,info=query_container(device,bid,'data')
        if info['status']==0:
            base=Path(raw.stdout.strip()).resolve()
            report=base/'Documents/Orchid-build.json'
            if report.exists():
                require(report.resolve().parent==base/'Documents' and device.lower() in str(base).lower() and report.stat().st_size<65536,'unexpected report')
                shutil.copyfile(report,out/report.name)
        require(rc==0 and all('SWB_VIEW_PASS '+str(i) in lines for i in [1,2]),'UIKit workload failed')
        report=json.loads((out/'Orchid-build.json').read_bytes())
        require(report['passed'] and report['platform']==7 and report['attempt']==2,'missing simulator success')
        print('SWBUILD_UI_PASS',selection,flush=True)
    finally:
        run('xcrun','simctl','shutdown',device)
        run('xcrun','simctl','delete',device)

def pack(mode,build,rev,source,swift,sample,out,work):
    license_text=notices(rev,swift,sample)
    cases=['sim','device'] if mode=='app' else [mode.split('-')[1]]
    status={}
    for tag in cases:
        try:
            binary=build(tag,exe)
            require(binary is not None,'build failed')
            app=package(binary,tag,out,work,license_text)
            if tag=='sim':exercise(app,source,out,work)
            status[tag]='executed' if tag=='sim' else 'packaged'
        except Exception as exc:
            import traceback
            traceback.print_exc()
            status[tag]='failed'
        (out/'result.json').write_text(json.dumps(status,indent=2)+'\n')
    require('failed' not in status.values(),'review application results')
    print('SWBUILD_VALIDATED',mode,flush=True)
