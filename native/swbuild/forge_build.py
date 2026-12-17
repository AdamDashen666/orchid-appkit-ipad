"""Build Swift Build with a fixed native compiler driver and exercise its real IPA outputs."""
from pathlib import Path
import json, os, plistlib, sys, shutil, subprocess, zipfile
from install import cli,run,require,digest,create,query_container
from install_test import install_own
from app_build import notices,package

def configure(source,sample):
    driver=sample/'OrchidDriver'
    (driver/'include').mkdir(parents=True)
    (sample/'Forge').mkdir()
    for item in ['Archive.h','Archive.m','Build.h','Tooling.h']:
        shutil.copy2(source.parent/item,driver/item)
    for item in ['Project.h','Project.m']:shutil.copy2(Path('editor')/item,driver/item)
    shutil.copyfile(source/'forge/OrchidDriver.h',driver/'include/OrchidDriver.h')
    shutil.copyfile(source/'forge/Driver.m',driver/'Driver.m')
    for f in [source/'Workbench.swift',source/'forge/Forge.swift',source/'forge/Editor.swift']:
        shutil.copyfile(f,sample/'Forge'/f.name)
    package=sample/'Package.swift'
    before=package.read_text()
    extra="""
        .target(name:"OrchidDriver",path:"OrchidDriver",
            cSettings:[.unsafeFlags(["-fobjc-arc","-fblocks"])],linkerSettings:[.linkedLibrary("z")]),
        .executableTarget(name:"OrchidForge",dependencies:[.target(name:"OrchidDriver"),
            fromCore("SwiftBuild"),fromCore("SWBBuildService"),fromCore("SWBProjectModel")],
            path:"Forge",swiftSettings:[.swiftLanguageMode(.v5)]),
"""
    require(before.count('    targets:[')==1,'target declaration mismatch')
    package.write_text(before.replace('    targets:[','    targets:['+extra))
    cli('ruby','native/project.rb')
    cli('ruby','native/pulse.rb')

def add_engine(app,tag,out):
    require(os.environ.get('ORCHID_SOURCE_ENGINE') and os.environ.get('ORCHID_SOURCE_SHA256'),'source compiler required')
    sdk='iphoneos' if tag=='device' else 'iphonesimulator'
    cc=app/'Frameworks/OrcCC.framework'
    subprocess.run([sys.executable,'native/layout.py',app/'Native',sdk,'--editor','--standard'],check=True)
    shutil.copyfile('native/Updated.swift',app/'Native/Updated.swift')
    subprocess.run([sys.executable,'native/engine.py',sdk,cc],check=True)
    info=plistlib.loads((cc/'Info.plist').read_bytes())
    info['CFBundleIdentifier']='org.localtest.orchidforge.orccc'
    (cc/'Info.plist').write_bytes(plistlib.dumps(info))
    (cc/'OrcCC').chmod(0o755)
    cli('install_name_tool','-id','@rpath/OrcCC.framework/OrcCC',cc/'OrcCC')
    cli('codesign','--force','--sign','-',cc)
    (out/(tag+'-engine.txt')).write_text(cli('xcrun','vtool','-show-build',cc/'OrcCC')+'\n'+cli('otool','-L',cc/'OrcCC')+'\n')
    print('FORGE_ENGINE',tag,digest(cc/'OrcCC'),flush=True)

def run_ui(device,name,work,out):
    result=work/(name+'.xcresult')
    build=name=='ForgeUI'
    log=out/(name+'.log')
    with log.open('wb') as f:
        resultcode=subprocess.run(['xcodebuild','test' if build else 'test-without-building',
            '-project',work/'EditorChecks.xcodeproj','-scheme','EditorChecks','-destination',
            'platform=iOS Simulator,id='+device,'-derivedDataPath',work/'Derived','-parallel-testing-enabled','NO',
            '-only-testing:OrchidUITests/'+name,'-resultBundlePath',result],stdout=f,stderr=subprocess.STDOUT,timeout=1250).returncode
    lines=log.read_text(errors='replace').splitlines()
    print('\n'.join([s[:260] for s in lines if any(tok in s for tok in ['error:','FORGE_','SWB_OP'])][:45]+lines[-7:]),flush=True)
    temp=work/(name+'-attachments')
    run('xcrun','xcresulttool','export','attachments','--path',result,'--output-path',temp,timeout=165)
    if (temp/'manifest.json').is_file():
        for case in json.loads((temp/'manifest.json').read_bytes()):
            for item in case.get('attachments',[]):
                for key in ['Forge-1','Forge-2','Forge-3','Child-49','Child-52']:
                    if key in item.get('suggestedHumanReadableName',''):
                        path=(temp/item['exportedFileName']).resolve()
                        require(path.parent==temp.resolve(),'unexpected attachment path')
                        shutil.copyfile(path,out/(key+'.png'))
    return resultcode

def exercise(app,out,work):
    sys.path[:0]=[str(Path(p).resolve()) for p in ['native','scripts']]
    from check_export import check_export
    device,spec=create()
    try:
        (out/'selected.json').write_text(json.dumps(spec,indent=2)+'\n')
        cli('xcrun','simctl','bootstatus',device,'-b',timeout=540)
        install_own(device,app)
        project=Path('editor/project.rb').read_text()
        (work/'Forge.rb').write_text(project.replace('../editor/EditorUI.swift','../native/swbuild/forge/ForgeUI.swift'))
        cli('ruby',work/'Forge.rb')
        status=run_ui(device,'ForgeUI',work,out)
        logs=run('xcrun','simctl','spawn',device,'log','show','--style','compact','--last','25m','--predicate',
                 'process == "OrchidForge" AND eventMessage BEGINSWITH "ORCHID_FORGE"',timeout=200)
        (out/'events.log').write_text(logs.stdout)
        print(logs.stdout[-2200:])
        require(status==0,'client failed to build or recover')
        path,info=query_container(device,'org.localtest.orchidforge','data')
        docs=Path(path.stdout.strip()).resolve()/'Documents'
        require(info['status']==0 and device.lower() in str(docs).lower() and docs.is_dir(),'unexpected documents directory')
        audit=docs.parent/'Library/Caches/Forge-Audit.json'
        require(audit.is_file() and audit.resolve()==audit and 400<audit.stat().st_size<=65536,'missing simulator audit')
        shutil.copyfile(audit,out/audit.name)
        print('FORGE_AUDIT',digest(audit),flush=True)
        expected={f'Orchard-0{i}.{kind}' for i in [1,2] for kind in ['ipa','sim.zip']}
        require({f.name for f in docs.glob('Orchard-*')}==expected,'unexpected output after error recovery')
        for file in sorted(expected):
            inp=docs/file
            require(not inp.is_symlink() and inp.resolve().parent==docs and inp.stat().st_size<32*2**20,'invalid result')
            shutil.copyfile(inp,out/file)
            check_export(out/file,file.endswith('sim.zip'))
        for i,name in [(1,'FirstChildUI'),(2,'SecondChildUI')]:
            dst=work/('trial-'+str(i))
            with zipfile.ZipFile(out/f'Orchard-0{i}.sim.zip') as z:z.extractall(dst)
            child=dst/'Payload/Orchard.app'
            (child/'Orchard').chmod(0o755)
            cli('codesign','--force','--sign','-',child)
            cli('codesign','--verify','--strict',child)
            install_own(device,child)
            require(run_ui(device,name,work,out)==0,'child launch '+name)
        print('FORGE_SIM_PASS',spec,flush=True)
    finally:
        run('xcrun','simctl','shutdown',device)
        run('xcrun','simctl','delete',device)

def pack(mode,build,rev,source,swift,sample,out,work):
    license_text=notices(rev,swift,sample)
    tags=['sim','device'] if mode=='forge' else [mode.split('-')[-1]]
    result={}
    for tag in tags:
        try:
            binary=build(tag,'OrchidForge')
            require(binary is not None,'compile failed')
            app=package(binary,tag,out,work,license_text,forge=True)
            if tag=='sim':exercise(app,out,work)
            else:
                subprocess.run([sys.executable,'native/engine_inspect.py',out/'OrchidForge-resign.ipa',
                    '--report',out/'packaged-compiler.json'],check=True)
            result[tag]='executed' if tag=='sim' else 'packaged'
        except Exception:
            import traceback
            traceback.print_exc()
            result[tag]='failed'
        (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    require('failed' not in result.values(),'review native client evidence')
    print('SWBUILD_VALIDATED',mode,flush=True)
