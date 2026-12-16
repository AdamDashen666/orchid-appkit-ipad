"""Compare SDK selection for an isolated, locally generated SwiftPM product on Darwin."""
from pathlib import Path
import sys,subprocess,json,os,re
sys.path.insert(0,str(Path('host').resolve()))
from install import cli,run,create,require,digest
from sdk_types import newest
work=Path('work').resolve()
out=Path('out').resolve()
sample=work/'Article'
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

def test(tag,mode,sim):
    sdk,target,platform={'device':('iphoneos','arm64-apple-ios18.0','IOS'),
        'sim':('iphonesimulator','arm64-apple-ios18.0-simulator','IOSSIMULATOR')}[tag]
    path=cli('xcrun','--sdk',sdk,'--show-sdk-path')
    cmd=['xcrun']
    if mode=='xcrun':cmd+=['--sdk',sdk]
    cmd+=['swift','build','--package-path',str(sample),'--triple',target,'--sdk',path,'-j','3',
          '--scratch-path',str(work/(mode+'-'+tag)),'-Xswiftc','-gnone','-Xcc','-g0']
    if mode in ('link','xcrun','sdkenv','explicit'):
        cmd+=['-Xlinker','-syslibroot','-Xlinker',path]
    if mode=='explicit':cmd+=['-Xswiftc','-sdk','-Xswiftc',path]
    if mode=='driver':cmd+=['-Xswiftc','-Xcc','-Xswiftc','-isysroot','-Xswiftc','-Xcc','-Xswiftc',path]
    env=os.environ.copy()
    if mode=='sdkenv':env['SDKROOT']=path
    result=subprocess.run(cmd+['-v'],cwd=work,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace',timeout=440)
    text=result.stdout.replace(str(work),'<work>').replace(str(Path.home()),'<home>')
    lines=[v for v in text.splitlines() if 'warning:' in v or 'error:' in v or '/clang ' in v or '/ld ' in v or '/swiftc ' in v]
    (out/(tag+'-'+mode+'.txt')).write_text('\n'.join(lines)+'\n')
    entry=dict(target=target,sdk=Path(path).name,status=result.returncode,
         warning=text.count('[-Wincompatible-sysroot]'),paths=sorted(set(re.findall(r'/(MacOSX[^/\s]*\.sdk|iPhone[^/\s]*\.sdk)(?=\s|/|$)',text))))
    if result.returncode==0:
        binary=Path(subprocess.check_output(cmd+['--show-bin-path'],env=env,cwd=work,text=True).strip())/'Article'
        require(binary.is_file() and work in binary.resolve().parents,'wrong build product')
        build=cli('xcrun','vtool','-show-build',binary)
        check=cli('otool','-L',binary)
        require('UIKit.framework/UIKit' in check and re.findall(r'^\s*platform\s+(\S+)',build,re.M)==[platform],'wrong output platform')
        entry.update(platform=platform,sha=digest(binary),minos=re.findall(r'^\s*minos\s+(\S+)',build,re.M)[0])
        if tag=='sim':
            answer=cli('xcrun','simctl','spawn',sim,binary,timeout=180)
            require(answer=='SDKSAMPLE SIMULATOR 42 UIView','wrong runtime')
            entry['answer']=answer
    print('SDK_RESULT',tag,mode,entry['status'],entry['warning'],entry.get('platform'),entry.get('answer'),flush=True)
    return entry

def main():
    os.environ['DEVELOPER_DIR']=str(newest()/'Contents/Developer')
    product()
    device,spec=create()
    try:
        cli('xcrun','simctl','bootstatus',device,'-b',timeout=500)
        data=dict(host=cli('xcodebuild','-version'),swift=cli('xcrun','swift','--version'),device=spec,results={})
        for mode in ['plain','link','xcrun','sdkenv','explicit','driver']:
            for tag in ['sim','device']:
                data['results'][mode+'-'+tag]=test(tag,mode,device)
                (out/'sdk.json').write_text(json.dumps(data,indent=2)+'\n')
        print('SDK_MATRIX_COMPLETE',len(data['results']))
    finally:
        run('xcrun','simctl','shutdown',device)
        run('xcrun','simctl','delete',device)
if __name__=='__main__':main()
