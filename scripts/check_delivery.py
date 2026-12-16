"""Check the extracted Orchid lab release without network access. Run with Python 3.10+."""
from pathlib import Path
import argparse,json,hashlib,subprocess,zipfile,sys,shutil,re,struct,plistlib,tempfile
sys.dont_write_bytecode=True
from compare_signing import compare,snapshot
from check_ipa import require
from retag import commands
from windows_replay import text_section,load,rebuild

def hash_file(file):
    h=hashlib.sha256()
    with file.open('rb') as f:
        for block in iter(lambda:f.read(1048576),b''):h.update(block)
    return h.hexdigest()

def manifest(root):
    paths=set()
    for line in (root/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
        digest,rel=line.split('  ',1)
        file=root/rel
        require(re.fullmatch('[a-f0-9]{64}',digest) and root in file.resolve().parents and rel not in paths,'bad manifest entry')
        require(file.is_file() and hash_file(file)==digest,'hash mismatch '+rel)
        paths.add(rel)
    require({'IPA/Orchid-resign.ipa','Compatibility/MacProbe-resign.ipa','Examples/TrailStats-01.wasm'}<=paths,'manifest lacks key products')
    print('MANIFEST_MATCH',len(paths),'listed files. Validate the outer archive digest separately.')

def instructions(root):
    with zipfile.ZipFile(root/'Evidence/Conversion/Orchid-mac.zip') as z:
        mac=z.read('Orchid.app/Contents/MacOS/Orchid')
    with zipfile.ZipFile(root/'IPA/Orchid-resign.ipa') as z:
        ios=z.read('Payload/Orchid.app/Orchid')
        info=plistlib.loads(z.read('Payload/Orchid.app/Info.plist'))
    def platform(b):
        x,=[pos for c,pos,n in commands(b) if c==0x32]
        return x,struct.unpack_from('<III',b,x+8)
    src,old=platform(mac)
    dest,new=platform(ios)
    require(old[0]==1 and new[0:2]==(2,17<<16),'unexpected Mach-O platforms')
    locally=bytearray(mac)
    struct.pack_into('<III',locally,src+8,*new)
    rebuilt=rebuild(locally)
    require(load(rebuilt)==load(ios),'unexpected dylib load commands')
    code=text_section(mac)
    require(code and code==text_section(ios)==text_section(rebuilt),'unexpected __text')
    print('ORCHID_TEXT_AND_LOADS_MATCH',info['CFBundleShortVersionString'],info['CFBundleVersion'],len(code),hashlib.sha256(code).hexdigest())
    return info

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',nargs='?',type=Path,default=Path(__file__).resolve().parents[1])
    p.add_argument('--wasi',action='store_true',help='use Node to replay the pinned trusted sample')
    p.add_argument('--emulate',action='store_true',help='also run isolated ARM64 arithmetic via Unicorn')
    opts=p.parse_args()
    root=opts.folder.resolve()
    manifest(root)
    if not __debug__:raise RuntimeError('Run without Python optimization so test assertions are enabled')
    sys.path.insert(0,str(root/'Tools'))
    from windows_pair import check
    from verify_host import inspect
    from verify_text import verify as text_probe
    from verify_research import check as research
    from test_device_report import test as report_tests
    from retest import check as retest
    from engine_inspect import read as read_engine,inspect as engine_abi
    main=root/'Evidence/Simulator/26.2'
    retest(main)
    for folder in sorted(main.parent.iterdir()):
        if folder.is_dir() and folder!=main:retest(folder,main)
    evidence=root/'Evidence'
    research(root)
    report_tests()
    texts=evidence/'RichText'
    first=texts/'Text-macos-15'
    second=texts/'Text-xcode-27'
    for item in (first,second):text_probe(item)
    for f in ['iphoneos-exports.txt','forwarded.txt']:
        require((first/f).read_bytes()==(second/f).read_bytes(),'different bridge exports')
    require((first/'StudioText-resign.ipa').read_bytes()==(root/'Compatibility/StudioText-resign.ipa').read_bytes(),'unexpected text application')
    bindings=evidence/'Bindings'
    if bindings.exists():
        mac=bindings/'Binding-macos-15'
        later=bindings/'Binding-xcode-27'
        for directory in [mac,later]:text_probe(directory)
        for f in ['iphoneos-exports.txt','forwarded.txt']:
            require((mac/f).read_bytes()==(later/f).read_bytes(),'inconsistent bindings export list')
        require((mac/'StudioInspector-resign.ipa').read_bytes()==(root/'Compatibility/StudioInspector-resign.ipa').read_bytes(),'incorrect bindings IPA')
        from verify_loader import summarize
        with tempfile.TemporaryDirectory() as tmp:
            scratch=Path(tmp)
            summarize(evidence/'Loader',mac/'iphoneos-exports.txt',scratch)
            for file in scratch.iterdir():
                require(file.read_text(encoding='utf-8-sig')==(evidence/'Loader-Bindings'/file.name).read_text(encoding='utf-8-sig'),'binding comparison '+file.name)
    if (evidence/'Install-Controls').exists():
        from verify_install import collect,export
        from test_install import check as tamper_test
        tamper_test(evidence/'Install-Controls')
        with tempfile.TemporaryDirectory() as tmp:
            scratch=Path(tmp)
            summary=collect(evidence/'Install-Controls')
            export(summary,scratch)
            for file in scratch.iterdir():
                require(file.read_bytes()==(evidence/'Install-Controls'/file.name).read_bytes(),'install evidence discrepancy '+file.name)
            totals={r['version']:r['entitlementKeys'] for r in summary['extension-inventory']}
            for file in (evidence/'Images').glob('*/49513384835/Xcode_*.json'):
                details=json.loads(file.read_bytes())
                require(len(details['entitlementKeys'])==totals[details['bundle']['CFBundleShortVersionString']],'independent key count discrepancy')
    if (evidence/'Grid').exists():
        from verify_grid import export as grid
        with tempfile.TemporaryDirectory() as tmp:
            expected=Path(tmp)/'grid.csv'
            grid(evidence/'Grid',expected)
            require(expected.read_bytes()==(evidence/'Grid/grid.csv').read_bytes(),'grid observations changed')
    hosts=[]
    for folder in sorted((evidence/'Stock-Xcode').glob('*/ide.json')):
        gui='guiBuild' in json.loads(folder.read_bytes())
        report=inspect(folder.parent,gui)
        require(gui and report==json.loads((folder.parent/'result.json').read_bytes())[0],'unverified GUI evidence')
        hosts.append(report['version'])
        print('HOST_IDE_EVIDENCE',report['version'],'Product Build',gui,'CLI',report['cli'])
    loader=evidence/'Loader'
    if (loader/'intersection.json').exists():
        import verify_types,verify_loader
        with tempfile.TemporaryDirectory() as tmp:
            scratch=Path(tmp)
            verify_loader.summarize(loader,first/'iphoneos-exports.txt',scratch)
            if (loader/'declared-apis.csv').exists():
                require(sorted(hosts)==verify_types.VERSIONS,'missing GUI run')
                verify_types.export(verify_types.evaluate(evidence/'Stock-Xcode',loader),scratch/'declared-apis.csv')
            for f in scratch.iterdir():
                require(f.read_text(encoding='utf-8-sig')==(loader/f.name).read_text(encoding='utf-8-sig'),'loader discrepancy '+f.name)
    about=instructions(root)
    build=int(about['CFBundleVersion'])
    revisions=json.loads((root/'Source/revisions.json').read_bytes())
    if build>=16:
        from verify_research import workspace
        require(sorted(p.name for p in main.parent.iterdir() if p.is_dir())==['18.5','26.2','27.2'],'need three M4 test data sets')
        require((evidence/'Bindings').is_dir() and (evidence/'Install-Controls').is_dir(),'missing controls')
        for case in main.parent.iterdir():
            if not case.is_dir():continue
            actual=json.loads((case/'selected.json').read_bytes())
            require(actual['runtime']==case.name and ('11-inch' if case==main else '13-inch') in actual['device'],'wrong mock device or runtime')
            require((case/'Orchard-04.ipa').exists() and 'ORCHID_WORKSPACE_PASS' in (case/'ui.log').read_text(encoding='utf-8'),'missing workspace test')
            if build>=18:require((case/'File-Tree.png').stat().st_size>10000,'missing file tree')
        doc=json.loads((evidence/('Build-'+str(build)+'.json')).read_bytes())
        archive='Orchid-'+about['CFBundleShortVersionString']+'-build'+str(build)+'.zip'
        require(doc['headSha']==revisions[archive] and any(j['name']=='editor' and j['conclusion']=='success' for j in doc['jobs']),'build source mismatch')
        with zipfile.ZipFile(root/'Examples/Expedition-workspace.zip') as project,zipfile.ZipFile(root/'IPA/Orchid-resign.ipa') as ipa:
            archived={n for n in project.namelist() if not n.endswith('/')}
            prefix='Payload/Orchid.app/'
            embedded={n[len(prefix):] for n in ipa.namelist() if n.startswith(prefix+'Expedition/') and not n.endswith('/')}
            require(archived==embedded and len(archived)>5,'workspace archives differ')
            for n in archived:require(ipa.read(prefix+n)==project.read(n),'workspace source mismatch')
        for t in ['fixture.log','fixture-raw.log']:
            test=(evidence/'Signing'/t).read_text(encoding='utf-8')
            require(test.count('LOCAL_RESIGN_FIXTURE_PASS')==(2 if t=='fixture-raw.log' else 5),'incomplete fixture')
        print('EDITOR_WORKSPACE_RELEASE_PASS',build,doc['headSha'])
    embedded,packaged=read_engine(root/'IPA/Orchid-resign.ipa')
    actual=engine_abi(embedded,packaged=packaged)
    expected=json.loads((root/'Evidence/Compiler/engine-verified.json').read_bytes())
    source_key='source-engine.zip' if 'source-engine.zip' in expected else 'libXToolCompilerEngine.dylib.zip'
    require(actual==expected['Orchid-resign.ipa'] and actual['text']==expected[source_key]['text'],'unexpected compiled engine')
    if build>=16:
        require((build%2==1)==(source_key=='source-engine.zip'),'compiler build revision mismatch')
        if source_key=='source-engine.zip':
            require(expected[source_key]['sha256']!='5a5d08891aa712661eb602296e4d64acb41b67c0bbccb12c2cd9d9ab186aabfa','prebuilt source conflict')
            provenance=(evidence/'Compiler/engine-source.txt').read_text().split()
            require(len(provenance)==2 and provenance[1]==expected[source_key]['sha256'],'bad compiler source provenance')
        else:require(expected[source_key]['sha256']=='5a5d08891aa712661eb602296e4d64acb41b67c0bbccb12c2cd9d9ab186aabfa','unexpected precompiled version')
    print('ORCHID_ENGINE_CONFIRMED',actual['textBytes'],actual['text'])
    del embedded
    apps=sorted((root/'IPA').glob('*-resign.ipa'))+sorted((root/'Compatibility').glob('*-resign.ipa'))
    signed={}
    for file in apps:
        signed[file.name]=snapshot(file)
    for name,base in [('Orchard-01','Orchard'),('Orchard-02','Orchard'),('Orchard-03','Updated'),('Pulse-01','Pulse')]:
        compare(snapshot(root/'Examples'/(name+'.ipa'),editor_export=True),signed[base+'-resign.ipa'])
    if build>=16:
        compare(snapshot(root/'Examples/Orchard-04.ipa',editor_export=True),signed['Orchard-resign.ipa'])
    check(root/'Windows/Products',root/'Windows/Mac-tests',emulate=opts.emulate,read_only=True)
    for f in (root/'Source').glob('*.zip'):
        with zipfile.ZipFile(f) as archive:
            require(archive.testzip() is None and re.fullmatch(b'[a-f0-9]{40}',archive.comment),'broken source archive')
            require(archive.comment.decode()==revisions[f.name],'incorrect source revision '+f.name)
            print('SOURCE_ARCHIVE',f.name,archive.comment.decode())
    if opts.wasi:
        require(shutil.which('node'),'Node required for --wasi')
        subprocess.run(['node',root/'Tools/replay.mjs',root/'Examples',
            '4016509c6776ad883abd9c31160cbca6bdccb8b0c807b61e78f21a1be95b6114'],check=True)
    print('RELEASE_CHECK_PASS',len(apps),'lab bundles plus four Windows applications. Physical iPad and Apple trust not tested.')

if __name__=='__main__':main()
