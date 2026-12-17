"""Exercise a previously built editor with an independently sandboxed document owner."""
from pathlib import Path
import sys, os, json, tarfile, hashlib, re, subprocess, plistlib, shutil, zipfile
sys.path[:0]=[str(Path(p).resolve()) for p in ['host','native','scripts']]
from install import run, cli, create, require, digest, query_container
from install_test import install_own
from check_export import check_export
from compare_signing import snapshot
src=Path('editor/handoff')
work=Path('work').resolve()
out=Path('out').resolve()
client=work/'iphonesimulator/Payload/Orchid.app'
origin=work/'StudioSource.app'
infile='DailyMeasure.swift'
project='Field Notes'
prefix='org.localtest.'

def extract(archive,expected):
    require(re.fullmatch('[a-f0-9]{64}',expected) and digest(archive)==expected,'unexpected simulator archive')
    with tarfile.open(archive) as files:
        items=files.getmembers()
        require(0<len(items)<1200 and sum(m.size for m in items)<600000000,'archive bounds')
        require(all(m.isfile() or m.isdir() for m in items),'links or special files not allowed')
        names=set()
        for item in items:
            path=item.name
            require(not path.startswith('/') and '..' not in path.split('/') and '\\' not in path and path not in names,'invalid path')
            names.add(path)
            if not item.isfile():continue
            if path.startswith('work/iphonesimulator/Payload/Orchid.app/'):
                dest=Path(path)
                require(client in dest.resolve().parents and not dest.exists(),'unexpected output')
                dest.parent.mkdir(exist_ok=True,parents=True)
                with files.extractfile(item) as f:dest.write_bytes(f.read())
                dest.chmod(0o755 if item.mode&0o111 else 0o644)
        original=files.extractfile('out/simulator-sha256.txt').read()
    (out/'simulator-sha256.txt').write_bytes(original)
    inputs={row.split()[1]:row.split()[0] for row in original.decode().splitlines()}
    version=plistlib.loads((client/'Info.plist').read_bytes())['CFBundleVersion']
    paths=['Orchid','Frameworks/AppKitShim.framework/AppKitShim','Frameworks/OrcCC.framework/OrcCC']
    if int(version)>=24:paths.append('Frameworks/OrchidPlan.framework/OrchidPlan')
    for p in paths:
        require(inputs[(client/p).relative_to(Path.cwd()).as_posix()]==digest(client/p),'editor identity')
    require(int(version)>=20,'editor lacks NSOpenPanel')
    print('HANDOFF_SAME_EDITOR',version,expected,flush=True)

def assemble():
    ex=origin/'Examples'
    shutil.copytree(client/'Native/Examples',ex/project)
    (ex/infile).write_bytes(b'print(6 * 7)\n')
    shutil.copyfile('native/Updated.swift',ex/project/'Score.swift')
    physical={p.relative_to(ex).as_posix():digest(p) for p in ex.rglob('*') if p.is_file()}
    (out/'seed.json').write_text(json.dumps(physical,indent=2)+'\n')
    scenes={'UIWindowSceneSessionRoleApplication':[dict(UISceneConfigurationName='Main',UISceneDelegateClassName='OriginScene')]}
    meta=dict(CFBundleDisplayName='Studio Source',CFBundleName='Studio Source',CFBundleExecutable='StudioSource',
        CFBundleIdentifier=prefix+'orchidorigin',CFBundlePackageType='APPL',CFBundleVersion='1',CFBundleShortVersionString='1.0',
        MinimumOSVersion='17.0',CFBundleSupportedPlatforms=['iPhoneSimulator'],UIDeviceFamily=[2],LSRequiresIPhoneOS=True,
        UIFileSharingEnabled=True,LSSupportsOpeningDocumentsInPlace=True,UILaunchScreen={},
        UIApplicationSceneManifest=dict(UIApplicationSupportsMultipleScenes=False,UISceneConfigurations=scenes))
    (origin/'Info.plist').write_bytes(plistlib.dumps(meta))
    base=Path('editor/EditorUI.swift').read_text()
    browser=Path('launch/FilesUI.swift').read_text()
    methods=browser[ browser.index('    func findInBrowser('):browser.index('    func testFiles(') ]
    methods=methods.replace('"Distance"','"DailyMeasure"')
    frontend=base[:base.index('    func testEditAndReopen(')].replace('class EditorUI','class HandoffUI')
    child=base[base.index('private func expectChildLabel'):base.index('final class OrchardChildUI')]
    (work/'Transfer.swift').write_text(frontend+methods+(src/'Handoff.swift').read_text()+'\n'+child)
    (work/'Handoff.rb').write_text(Path('editor/project.rb').read_text().replace('../editor/EditorUI.swift','Transfer.swift'))

def runui(device,name,build,screens,retry=False):
    result=work/(name+('-restart' if retry else '')+'.xcresult')
    text=out/(name+'.log')
    with text.open('wb') as f:
        rc=subprocess.run(['xcodebuild','test' if build else 'test-without-building','-project',work/'EditorChecks.xcodeproj',
             '-scheme','EditorChecks','-destination','platform=iOS Simulator,id='+device,'-derivedDataPath',work/'Derived',
             '-parallel-testing-enabled','NO','-only-testing:OrchidUITests/'+name,'-resultBundlePath',result],
             stdout=f,stderr=subprocess.STDOUT,timeout=1500).returncode
    lines=text.read_text(errors='replace').splitlines()
    # A stalled test runner can exit before any case starts. Only retry
    # that specific state on an untouched simulator, retaining the whole
    # first log. An assertion, partial run, app failure or timeout is final.
    if rc and not retry and name=='HandoffUI':
        from verify_handoff import bootstrap_only
        if bootstrap_only('\n'.join(lines)):
            untouched=all(not any(docs(device,bid).iterdir()) for bid in ('orchidorigin','orchideditor'))
            if untouched:
                previous=out/'HandoffUI-bootstrap.log'
                require(not previous.exists(),'unexpected previous runner log')
                text.rename(previous)
                print('HANDOFF_RUNNER_RESTART empty-documents no-test-start',flush=True)
                return runui(device,name,build,screens,True)
    print('\n'.join([row[:270] for row in lines if any(key in row for key in ['error:','HANDOFF_','FILES_SELECT','ORCHARD_EDIT_PASS'])][:26]+lines[-10:]),flush=True)
    attach=work/(name+'-attachments')
    run('xcrun','xcresulttool','export','attachments','--path',result,'--output-path',attach,timeout=130)
    if (attach/'manifest.json').exists():
        for case in json.loads((attach/'manifest.json').read_bytes()):
            for item in case.get('attachments',[]):
                for key in screens:
                    if key in item.get('suggestedHumanReadableName',''):
                        path=(attach/item['exportedFileName']).resolve()
                        require(path.parent==attach,'invalid attachment')
                        shutil.copyfile(path,out/(key+'.png'))
                        break
    return rc

def docs(device,bid):
    raw,info=query_container(device,prefix+bid,'data')
    require(info['status']==0,'no container '+bid)
    root=Path(raw.stdout.strip()).resolve()/'Documents'
    require(device.lower() in str(root).lower() and root.exists(),'unexpected container')
    return root

def compare(originDocs,clientDocs):
    seed=json.loads((out/'seed.json').read_bytes())
    require(originDocs!=clientDocs and not (originDocs/'Import-01').exists() and not (clientDocs/'Examples').exists(),'isolation')
    src,copy={},{}
    for rel,sha in seed.items():
        src[rel]=digest(originDocs/'Examples'/rel)
        require(src[rel]==sha,'source modified')
        if rel==infile:
            val=clientDocs/'Import-01'/infile
            require(val.read_bytes()==b'print(7 * 8)' and digest(val)!=sha,'user edit missing')
        else:
            val=clientDocs/'Import-02'/Path(rel).relative_to(project)
            if rel.endswith('.xcscheme'):
                require(not val.exists(),'unsupported scheme unexpectedly imported')
                continue
            require(digest(val)==sha,'import file changed: '+rel)
        copy[rel]=digest(val)
    (out/'copy.json').write_text(json.dumps(dict(original=src,local=copy),indent=2)+'\n')
    require(len(copy)==5,'missing project files')
    print('HANDOFF_ISOLATED',len(seed),len(copy))

def export(device,container):
    for sim in [False,True]:
        file=out/('Orchard-01.sim.zip' if sim else 'Orchard-01.ipa')
        shutil.copyfile(container/file.name,file)
        check_export(file,sim)
        base=work/('from-sim' if sim else 'from-device')
        base.mkdir()
        cli('unzip','-q',file,'-d',base)
        app=base/'Payload/Orchard.app'
        cli('codesign','--force','--sign','-',app)
        cli('codesign','--verify','--strict',app)
        if sim:install_own(device,app)
        else:
            ipa=out/'Imported-resign.ipa'
            subprocess.run(['zip','-qry',ipa,'Payload'],cwd=base,check=True)
            snapshot(ipa)

def main():
    for p in (work,out):p.mkdir(exist_ok=True)
    extract(Path('simulator-only.tar'),os.environ['EDITOR_TAR'])
    assemble()
    cli('codesign','--verify','--deep','--strict',client)
    cli('xcrun','--sdk','iphonesimulator','clang','-target','arm64-apple-ios17.0-simulator','-O2','-fobjc-arc',
        '-framework','UIKit','-framework','Foundation',src/'Source.m','-o',origin/'StudioSource',timeout=210)
    cli('codesign','--force','-s','-',origin)
    cli('ruby',work/'Handoff.rb')
    device,selection=create()
    (out/'selected.json').write_text(json.dumps(selection,indent=2)+'\n')
    try:
        cli('xcrun','simctl','bootstatus',device,'-b',timeout=500)
        for app in [origin,client]:install_own(device,app)
        rc=runui(device,'HandoffUI',True,['Owner','No-browser','Source-browser','Source-opened','Source-edited',
                'Output-state','Menu-state','Menu-Failure','Before-edit','Project-browser','Project-opened','Project-built','Source-reopened','Failure','Files-failure','Files-local',
                'Files-export-start','Files-export-local','Files-export-failed','Files-export-done'])
        log=run('xcrun','simctl','spawn',device,'log','show','--style','compact','--last','25m','--predicate',
                'process == "Orchid" AND eventMessage BEGINSWITH "ORCHID"',timeout=170)
        (out/'events.log').write_text(log.stdout)
        require(rc==0,'editor UI test failed')
        target=docs(device,'orchideditor')
        if (client/'Frameworks/OrchidPlan.framework').is_dir():
            subprocess.run([sys.executable,'editor/studio_records.py',out,'--capture',target.parent,'--external','--negative'],check=True)
        compare(docs(device,'orchidorigin'),target)
        export(device,target)
        require(runui(device,'RebuiltChildUI',False,['Updated-52'])==0,'imported application did not launch')
        print('HANDOFF_VERIFIED',selection,flush=True)
    finally:
        run('xcrun','simctl','shutdown',device)
        run('xcrun','simctl','delete',device)

if __name__=='__main__':main()
