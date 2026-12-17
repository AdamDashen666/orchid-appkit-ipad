"""Compare SDK selection for an isolated, locally generated SwiftPM product on Darwin."""
from pathlib import Path
import sys,subprocess,json,os,re,struct
sys.path.insert(0,str(Path('host').resolve()))
sys.path.insert(0,str(Path('scripts').resolve()))
from install import cli,run,create,require,digest
from sdk_types import newest
from retag import commands,version
work=Path('work').resolve()
out=Path('out').resolve()
sample=work/'Article'

def product_info(raw,platform,sdk):
    """Inspect our own ARM64 executable without launching a second host tool."""
    builds=[]
    loads=[]
    require(struct.unpack_from('<I',raw,12)[0]==2,'expected MH_EXECUTE')
    for cmd,off,size in commands(raw):
        if cmd==0x32:
            require(size>=24,'short LC_BUILD_VERSION')
            builds.append(struct.unpack_from('<III',raw,off+8))
        elif cmd in (12,0x80000018,0x8000001f,0x80000023):
            pos=struct.unpack_from('<I',raw,off+8)[0]
            require(24<=pos<size and 0 in raw[off+pos:off+size],'bad load command string')
            loads.append(raw[off+pos:off+size].split(b'\0',1)[0].decode())
    require(builds==[({'IOS':2,'IOSSIMULATOR':7}[platform],version('18.0'),version(sdk))],
            'wrong deployment metadata '+str(builds))
    require('/System/Library/Frameworks/UIKit.framework/UIKit' in loads and
            not any('/AppKit.framework/' in c for c in loads),'wrong UI dependency')
    return dict(platform=platform,minos='18.0',sdkVersion=sdk,ui='UIKit')

def product():
    (sample/'Sources/Article').mkdir(parents=True)
    (sample/'Package.swift').write_text('''// swift-tools-version:6.2
import PackageDescription
let package=Package(name:"Article",platforms:[.iOS(.v18)],
    targets:[.executableTarget(name:"Article")])
''')
    (sample/'Sources/Article/main.swift').write_text('''import Foundation
import UIKit
#if os(iOS) && targetEnvironment(simulator)
let mode="SIMULATOR"
#elseif os(iOS)
let mode="DEVICE"
#else
#error("wrong platform")
#endif
print("SDKSAMPLE",mode,6*7,NSStringFromClass(UIView.self))
''')

def test(tag,mode,executables):
    sdk,target,platform={'device':('iphoneos','arm64-apple-ios18.0','IOS'),
        'sim':('iphonesimulator','arm64-apple-ios18.0-simulator','IOSSIMULATOR')}[tag]
    path=cli('xcrun','--sdk',sdk,'--show-sdk-path')
    cmd=['xcrun']
    if mode=='xcrun':cmd+=['--sdk',sdk]
    cmd+=['swift','build','--package-path',str(sample),'--triple',target,'--sdk',path,'-j','3',
          '--scratch-path',str(work/(mode+'-'+tag)),'-Xswiftc','-gnone','-Xcc','-g0']
    if mode in ('native','native-root','native-tool'):
        cmd+=['--build-system','native']
    if mode in ('link','xcrun','sdkenv','explicit','native-root'):
        cmd+=['-Xlinker','-syslibroot','-Xlinker',path]
    if mode=='swiftbuild':
        cmd+=['--build-system','swiftbuild']
    if mode=='explicit':cmd+=['-Xswiftc','-sdk','-Xswiftc',path]
    if mode=='driver':cmd+=['-Xswiftc','-Xcc','-Xswiftc','-isysroot','-Xswiftc','-Xcc','-Xswiftc',path]
    env=os.environ.copy()
    if mode=='sdkenv':env['SDKROOT']=path
    if mode in ('tool','toolclang','native-tool'):
        # Launch the chosen Swift driver directly. Package manifests are
        # compiled for macOS, so never force the device SDK on the manifest.
        env.pop('SDKROOT',None)
        cmd=[cli('xcrun','--find','swift')]+cmd[2:]
    if mode in ('clang','toolclang','both','via-driver','native-root'):
        option='-Xlinker-driver' if mode=='via-driver' else '-Xclang-linker'
        cmd+=['-Xswiftc',option,'-Xswiftc','-isysroot','-Xswiftc',option,'-Xswiftc',path]
    if mode in ('both','native-tool'):cmd+=['-Xlinker','-syslibroot','-Xlinker',path]
    print('SDK_BUILD',tag,mode,flush=True)
    result=subprocess.run(cmd+['-v'],cwd=work,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace',timeout=440)
    text=result.stdout.replace(str(work),'<work>').replace(str(Path.home()),'<home>')
    lines=[v for v in text.splitlines() if any(k in v for k in ['warning:','error:','/clang ','/ld ','/swiftc ','-platform_version '])]
    (out/(tag+'-'+mode+'.txt')).write_text('\n'.join(lines)+'\n')
    entry=dict(target=target,sdk=Path(path).name,status=result.returncode,
         warning=text.count('[-Wincompatible-sysroot]'),paths=sorted(set(re.findall(r'/(MacOSX[^/\s]*\.sdk|iPhone[^/\s]*\.sdk)(?=\s|/|$)',text))))
    if result.returncode==0:
        binary=Path(subprocess.check_output(cmd+['--show-bin-path'],env=env,cwd=work,text=True,timeout=190).strip())/'Article'
        require(binary.is_file() and work in binary.resolve().parents,'wrong build product')
        actual=cli('xcrun','--sdk',sdk,'--show-sdk-version',timeout=160)
        raw=binary.read_bytes()
        try:
            entry.update(product_info(raw,platform,actual))
        except RuntimeError as err:
            print('SDK_REJECTED',mode,tag,actual,err,flush=True)
            entry.update(rejected=str(err),expectedSDK=actual,sha=digest(binary))
            build=[struct.unpack_from('<III',raw,off+8) for cmd,off,size in commands(raw) if cmd==0x32 and size>=24]
            entry['buildVersions']=build
            return entry
        # The newer build system prints the swiftc driver invocation instead
        # of the child clang invocation. Keep the evidence types separate.
        link=[v for v in lines if '/clang ' in v and '--target='+target in v and 'Article' in v]
        driver=[v for v in lines if '/swiftc ' in v and '-target '+target in v and
            '-o ' in v and '/Article ' in v+' ' and '-emit-executable' in v]
        entry.update(sha=digest(binary),linkJobs=len(link),driverJobs=len(driver),
            targetSDK=any('--sysroot '+path in v for v in link),explicitRoot=any('-isysroot '+path in v for v in link),
            driverSDK=any('-sdk '+path in v and '-Xclang-linker -isysroot -Xclang-linker '+path in v for v in driver),
            deprecated=any('--build-system native' in v and 'deprecated' in v for v in lines))
        if tag=='sim':
            executables[mode]=binary
    print('SDK_RESULT',tag,mode,entry['status'],entry['warning'],entry.get('platform'),flush=True)
    return entry

def main():
    os.environ['DEVELOPER_DIR']=str(newest()/'Contents/Developer')
    product()
    # Finish and preserve all cross-compilation evidence before booting the
    # simulator. The first boot may temporarily starve unrelated host tools.
    data=dict(host=cli('xcodebuild','-version',timeout=210),swift=cli('xcrun','swift','--version',timeout=180),results={})
    print(data['host'],data['swift'],flush=True)
    def save():
        (out/'sdk.json').write_text(json.dumps(data,indent=2)+'\n')
    save()
    (out/'swift-build-help.txt').write_text(cli('xcrun','swift','build','--help',timeout=180))
    approach=os.environ.get('SDK_COMPARE','initial')
    modes={'confirmed':['native-root','clang'],
        'linker':['plain','native','native-root','native-tool','tool','clang','toolclang','both','via-driver','swiftbuild'],
        'initial':['plain','link','xcrun','sdkenv','explicit','driver']}[approach]
    executables={}
    for mode in modes:
        for tag in ['sim','device']:
            data['results'][mode+'-'+tag]=test(tag,mode,executables)
            save()
    require(executables,'all simulator builds rejected')
    device,spec=create()
    try:
        data['device']=spec
        save()
        cli('xcrun','simctl','bootstatus',device,'-b',timeout=530)
        for mode,binary in executables.items():
            entry=data['results'][mode+'-sim']
            require(digest(binary)==entry['sha'],'product was replaced')
            answer=cli('xcrun','simctl','spawn',device,binary,timeout=350)
            require(answer=='SDKSAMPLE SIMULATOR 42 UIView','wrong runtime')
            entry['answer']=answer
            print('SDK_RUNTIME',mode,answer,flush=True)
            save()
        clean=[mode for mode in modes if all(r['status']==0 and r['warning']==0 and
            ((r.get('targetSDK') and r.get('explicitRoot')) or r.get('driverSDK'))
            for r in (data['results'][mode+'-'+tag] for tag in ['sim','device']))]
        data['clean']=clean
        save()
        print('SDK_CLEAN',*clean)
        print('SDK_MATRIX_COMPLETE',len(data['results']))
        if approach=='confirmed':
            require(clean==modes and set(executables)==set(modes),'unverified linker selection')
        else:
            require(all(data['results']['plain-'+t]['status']==0 for t in ['sim','device']),'baseline failed')
        require(not any('rejected' in r for r in data['results'].values()),'review untrusted product metadata')
    finally:
        run('xcrun','simctl','shutdown',device)
        run('xcrun','simctl','delete',device)
if __name__=='__main__':main()
