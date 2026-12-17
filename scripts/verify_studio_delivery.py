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

def verify_origins(root):
    evidence=root/'Evidence'
    ci=evidence/'CI'
    book=load(ci/'primary.json')
    table=load(ci/'runs.json')
    runs={x['id']:x for x in table}
    require(len(runs)==len(table),'duplicate workflow record')
    for number,run in runs.items():
        require(run['url']==book['repository']+'/actions/runs/'+number and
                re.fullmatch('[a-f0-9]{40}',run['sha']),'invalid workflow reference')
    tracked=book['items']
    require(len(tracked)==8 and {s['path'] for s in tracked}==
        {'IPA/'+n+'-resign.ipa' for n in ['Orchid','OrchidBuild','OrchidForge','OrchidCheck']}|
        {'Evidence/Ink/Ink-xcode-27/OrchidInk-resign.ipa'}|
        {'Inputs/source-engine.zip','Inputs/studio.tar.gz','Update/Orchid-0.15.3-resign.ipa'},'wrong input inventory')
    for item in tracked:
        src=runs[item['run']]
        artifact,=[a for a in src['artifacts'] if a['id']==item['artifactID']]
        file=root/item['path']
        require(artifact['name']==item['artifact'] and item['commit']==src['sha'] and
             file.stat().st_size==item['bytes'] and digest(file)==item['sha256'],'wrong file '+item['path'])
    editor,=[i for i in tracked if i['path']=='IPA/Orchid-resign.ipa']
    selected=book['selected']
    require(selected['editor']==editor['run'] and all(number in runs for number in selected.values()),'unknown selection')
    def selected_assets(role,*names,runner=None):
        current=runs[selected[role]]
        require(all(any(a['name']==name and a['bytes']>0 and a['id']>0 and
                 re.fullmatch('sha256:[0-9a-f]{64}',a['digest']) for a in current['artifacts']) for name in names),
                'missing or incomplete archive for '+role)
        require(any(j['conclusion']=='success' and (not runner or runner in j['name']) for j in current['jobs']),
                'successful job missing for '+role)
    selected_assets('windows','Windows-products','Windows-mac-tests')
    selected_assets('winmatch','Windows-products','Windows-mac-tests')
    selected_assets('rebuild','Clean-rebuild')
    selected_assets('rebuild27','Clean-rebuild')
    selected_assets('ink','Ink-xcode-27')
    selected_assets('ink26','Ink-macos-26')
    require(selected['ink']!=selected['ink26'] and
            runs[selected['ink']]['sha']==runs[selected['ink26']]['sha'],'different Ink source')
    ink,=[i for i in tracked if i['path'].startswith('Evidence/Ink/')]
    require(ink['run']==selected['ink'],'unexpected Ink origin')
    selected_assets('bindings','Studio-bindings')
    selected_assets('replay26','Repeat-26.5')
    selected_assets('replay262','Repeat-26.2')
    selected_assets('objects','Object-pairs')
    selected_assets('additional','Additional-xcode-27')
    selected_assets('usage','Control-xcode-27')
    selected_assets('activeBind','Studio-bindings')
    for tag,target in [('15','macos-15'),('26','macos-26'),('','xcode-27')]:
        selected_assets('principal'+tag,'Principal-'+target)
    update,=[i for i in tracked if i['path'].startswith('Update/')]
    require(selected['refined']==update['run'] and selected['refined']!=selected['editor'],'invalid update')
    u=evidence/'Update'
    utar=book['updateSimulatorSHA256']
    require(re.fullmatch('[a-f0-9]{64}',utar) and utar!=book['simulatorSHA256'],'missing or repeated update hash')
    selected_assets('refined','Editor-evidence','simulator-only',runner='editor')
    selected_assets('fixMsg27','Messages-xcode-27')
    selected_assets('fixImport27','Import-xcode-27')
    for folder in sorted(u.glob('Retest-*')):
        version=folder.name[7:]
        if 'fix'+version in selected:
            selected_assets('fix'+version,'Repeat-'+version)
            require((folder/'tar-sha256.txt').read_text().split()[0]==utar,'wrong update archive')
        else:selected_assets('refined','Retest-'+version,runner=version)
    methods=load(u/'Messages-xcode-27/messages.json')
    require(methods['editorRun']==update['run'] and methods['tar']==utar,'wrong revised method source')
    require('HANDOFF_SAME_EDITOR 27 '+utar in (u/'Import-xcode-27/handoff.log').read_text(encoding='utf8').splitlines(),
            'different revised import source')
    selected_assets('standalone','Repeat-27.2')
    selected_assets('stand27','Repeat-27.2')
    selected_assets('sheets','Sheets-macos-15')
    for role in ['style','archive']:selected_assets(role,'Archive-xcode-27')
    for suffix,platform in [('15','macos-15'),('26','macos-26'),('27','xcode-27')]:
        selected_assets('import'+suffix,'Import-'+platform)
        if suffix!='15':selected_assets('messages'+suffix,'Messages-'+platform)
        for tool in ['Provider','Process']:
            role=tool.lower()
            selected_assets((role+suffix) if role+suffix in selected else role,tool+'-'+platform,runner=platform)
    for version in ['18.5','27.2']:
        if 'repeat'+version in selected:selected_assets('repeat'+version,'Repeat-'+version)
        else:selected_assets('editor','Retest-'+version,runner=version)
    source=runs[editor['run']]
    require(any(j['name']=='editor' and j['conclusion']=='success' for j in source['jobs']) and
            {'Editor-evidence','simulator-only'}<={a['name'] for a in source['artifacts']},'missing editor evidence')
    tar=book['simulatorSHA256']
    require(re.fullmatch('[a-f0-9]{64}',tar),'invalid test archive digest')
    report=load(evidence/'Bindings/bindings.json')
    require(report['run']==editor['run'] and report['packages']['iphonesimulator']['archive']==tar and
        report['packages']['iphoneos']['archive']==editor['sha256'],'binding evidence from another editor')
    gui=load(evidence/'Active/Bindings/bindings.json')
    require(gui['run']==update['run'] and gui['packages']['iphonesimulator']['archive']==utar and
            gui['packages']['iphoneos']['archive']==update['sha256'] and gui['activity']['run']==selected['usage']
            and gui['activity']['digest']==digest(evidence/'Active/Control-xcode-27/activity.json'),
            'different GUI sampling or editor')
    for runner in ('macos-26','xcode-27'):
        item=load(evidence/'Messages'/('Messages-'+runner)/'messages.json')
        require(item['editorRun']==editor['run'] and item['tar']==tar,'method evidence from another editor')
    for runner,version in [('macos-15','26.2'),('macos-26','26.5'),('xcode-27','27.2')]:
        folder=evidence/'Imports'/('Import-'+runner)
        require(load(folder/'selected.json')['platform']==version and
            ('HANDOFF_SAME_EDITOR '+report['packages']['iphonesimulator']['build']+' '+tar) in
            (folder/'handoff.log').read_text(encoding='utf8').splitlines(),'different transfer source or runtime')
    for version,source in [('26.2','Editor')]+[(v,'Retest-'+v) for v in ('18.5','26.2','26.5','27.2')]:
        folder=evidence/source
        info=load(folder/'selected.json')
        size='11-inch' if source=='Editor' else '13-inch'
        require(info['runtime']==version and size in info['device'],'different runtime or device')
        if source in ('Retest-26.2','Retest-26.5') or (folder/'tar-sha256.txt').exists():
            require((folder/'tar-sha256.txt').read_text().split()[0]==tar,'different repeat archive')
    from simulator_archive import validate,EXPECTED,REVISED
    require((tar,utar)==(EXPECTED,REVISED),'standalone inputs changed')
    for source,identifier in [(evidence,tar),(u,utar)]:
        standalone=source/'Standalone'
        require((standalone/'tar-sha256.txt').read_text().split()[0]==identifier,'standalone digest')
        rows=(source/'Editor/simulator-sha256.txt').read_text().splitlines()
        images={name:h for h,name in [s.split('  ',1)for s in rows]}
        require(len(images)==len(rows)==6,'bad simulator inventory')
        validate(standalone/'Standalone',images,identifier)
        log=(standalone/'standalone.log').read_text(encoding='utf8')
        require(log.count('INSTALL_OWN_CONFIRMED ')==3 and 'SIMULATOR_APP_LAUNCH_PASS ' in log,
                'missing standalone installation logs')
    print('ORIGINS_PASS',len(table),'runs',len(tracked),'published files and inputs',editor['run'],flush=True)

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
def overlay(evidence,apps,stage,folder,app,source_name=None):
    dst=stage/folder
    dst.mkdir()
    for p in (evidence/folder).iterdir():
        require(p.is_file(),'unexpected evidence directory '+p.name)
        merge(p,dst/p.name)
    ipa=app+'-resign.ipa'
    merge(apps/(source_name or ipa),dst/ipa)
    return dst

def check(root,deep=False):
    verify_manifest(root)
    verify_origins(root)
    src=root/'Source'
    evidence=root/'Evidence'
    apps=root/'IPA'
    expected={'Orchid','OrchidCheck','OrchidForge','OrchidBuild','MacProbe'}
    require({p.name for p in apps.iterdir()}=={name+'-resign.ipa' for name in expected},'unexpected IPA list')
    def run(script,*args):
        print('CHECK',script,flush=True)
        subprocess.run([sys.executable,'-X','utf8','-B',src/script,*args],cwd=src,check=True)
    run('scripts/verify_inputs.py',root)
    run('scripts/compare_rebuild.py','--record',apps/'Orchid-resign.ipa',evidence/'Rebuild')
    run('scripts/parser_locations.py',apps/'Orchid-resign.ipa',evidence/'Rebuild',evidence/'Rebuild-first')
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
        run('host/verify_routes.py',evidence,workspace/'routes')
        for filename in ['roots.csv','routes.csv','edges.csv']:
            require(digest(workspace/'routes'/filename)==digest(evidence/'Routes'/filename),'different dependency paths')
        run('host/verify_principal.py',evidence/'Principal',xcode,workspace/'principal')
        run('host/test_principal.py',evidence/'Principal')
        for filename in ['classes.csv','images.csv','combined.csv']:
            require(digest(workspace/'principal'/filename)==digest(evidence/'Principal'/filename),'principal comparison changed')
        active=evidence/'Active'
        run('host/verify_usage.py',active/'Control-xcode-27',evidence,workspace/'usage')
        run('host/test_usage.py',active/'Control-xcode-27',evidence)
        for filename in ['active.csv','processes.csv','counts.json']:
            require(digest(workspace/'usage'/filename)==digest(active/filename),'stock GUI records differ')
        run('native/swbuild/verify_sdk_matrix.py',evidence/'SDK','--csv',workspace/'sdk.csv')
        require(digest(workspace/'sdk.csv')==digest(evidence/'SDK/results.csv'),'different SDK selection results')
        run('editor/test_studio_input.py')
        run('host/test_studio_link.py')
        run('scripts/test_resource_seals.py',apps/'Orchid-resign.ipa')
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
        run('scripts/test_inspect_device.py',root)
        run('scripts/test_diagnostic.py',apps/'OrchidCheck-resign.ipa')
        run('scripts/test_entitlements.py')
        for test in ['Sheets-macos-15','Archive-xcode-27']:
            run('launch/verify_sheets.py',evidence/'Sheets'/test)
        require((evidence/'Style/sheetSigned.log').is_file(),'missing old alert comparison')
        run('launch/verify_sheets.py',evidence/'Style')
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
        providers=evidence/'Providers'
        run('host/verify_provider.py',providers,xcode,bindings,workspace/'providers.csv')
        require(digest(workspace/'providers.csv')==digest(providers/'results.csv'),'different framework providers')
        processes=evidence/'Processes'
        run('host/verify_process.py',processes,workspace/'processes.csv')
        require(digest(workspace/'processes.csv')==digest(processes/'results.csv'),'different IPC or child process cases')
        run('host/test_runtime_records.py',evidence)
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
        run('native/verify_windows_release.py',evidence/'Windows',editor,*(['--emulate'] if deep else []))
        run('native/verify_windows_release.py',evidence/'NativeMatch',editor,'--matching',*(['--emulate'] if deep else []))
        run('native/windows_modulehash.py',evidence/'Windows/Windows-products',evidence/'ModuleHash')
        replays=[evidence/('Retest-'+v) for v in ['18.5','26.2','26.5','27.2']]
        for folder in replays:run('editor/retest.py',folder,editor)
        run('editor/export_comparison.py',editor,workspace/'exports.csv',*replays,'--release')
        require(digest(workspace/'exports.csv')==digest(evidence/'exports.csv'),'repeated exports differ')
        run('editor/object_paths.py',evidence/'Objects','--editor',editor)
        run('native/compare_toolchains.py',evidence,workspace/'links.csv')
        run('native/test_toolchains.py',evidence/'NativeMatch/Controls')
        require(digest(workspace/'links.csv')==digest(evidence/'NativeMatch/links.csv'),'different linker comparison')
        handoffs=sorted((evidence/'Imports').glob('Import-*'))
        require({p.name for p in handoffs}=={'Import-macos-15','Import-macos-26','Import-xcode-27'},'external import tests incomplete')
        for folder in handoffs:
            run('editor/handoff/verify_handoff.py',folder,editor,*(['--emulate'] if deep else []))
        ink=evidence/'Ink'
        run('launch/verify_ink.py',ink/'Ink-xcode-27',evidence,workspace/'ink.json','--second',ink/'Ink-macos-26')
        run('launch/test_ink.py',ink/'Ink-xcode-27')
        require(digest(workspace/'ink.json')==digest(ink/'result.json') and
                'LOCAL_RESIGN_FIXTURE_PASS MacProbe signed images 2' in (ink/'resign.log').read_text(encoding='utf8'),
                'incorrect Ink verification or signing fixture')
        run('scripts/verify_update.py',root,*(['--deep'] if deep else []))
        run('scripts/verify_regression.py',evidence)
        run('scripts/render_report.py',root,workspace/'report.html')
        require(digest(workspace/'report.html')==digest(root/'实验结果.html'),'offline review page changed')
        if deep:
            run('scripts/verify_source.py',root)
            subprocess.run(['node',src/'scripts/test_local_review.cjs',workspace/'report.html',evidence],check=True)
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
    p.add_argument('--deep',action='store_true',help='Also use Git, Node.js, OpenSSL and Unicorn, and temporary storage for replays')
    opts=p.parse_args()
    check(opts.root.resolve(),opts.deep)
