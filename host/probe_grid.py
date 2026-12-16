"""Compare seven conditions on the same self-authored client. No device or stock IDE writes."""
from pathlib import Path
import hashlib,json,os,plistlib,re,shutil,struct,subprocess,sys,time
from install import create,cli,run,perform,require,query_container
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from windows_replay import text_section
from retag import commands

BASE=Path("work/iphonesimulator")
APP=BASE/'Payload/MacProbe.app'
MAC=BASE/'MacProbe-mac'
ID='org.localtest.macprobe'
# Two layouts use the same Mac metadata. All flat variants contain the same
# signed shim even when no load command references it.
CASES=('converted','desktop','flat-mac','flat-ios-info','sim-marker','sim-paths','mac-shim')
def digest(b):return hashlib.sha256(b).hexdigest()
def describe(file):
    raw=file.read_bytes()
    platform,=[struct.unpack_from('<III',raw,x+8) for c,x,n in commands(raw) if c==0x32]
    libs=[line.strip().split()[0] for line in cli('otool','-L',file).splitlines()[1:]]
    return dict(platform=list(platform),libraries=libs,text=digest(text_section(raw)),executable=digest(raw))

def make(name):
    dest=Path('work/grid')/name/'MacProbe.app'
    flat=name!='desktop'
    if flat:
        shutil.copytree(APP,dest)
        exe=dest/'MacProbe'
        info=dest/'Info.plist'
    else:
        exe=dest/'Contents/MacOS/MacProbe'
        info=dest/'Contents/Info.plist'
        exe.parent.mkdir(parents=True)
        shutil.copytree(APP/'Frameworks',dest/'Contents/Frameworks')
    if name in ('desktop','flat-mac'):
        info.write_bytes(plistlib.dumps(dict(CFBundleIdentifier=ID,CFBundleExecutable='MacProbe',
            CFBundleName='MacProbe',CFBundlePackageType='APPL',CFBundleVersion='1',CFBundleShortVersionString='1.0',
            LSMinimumSystemVersion='14.0',CFBundleSupportedPlatforms=['MacOSX'])))
    if name in ('desktop','flat-mac','flat-ios-info','mac-shim'):
        shutil.copyfile(MAC,exe)
    if name in ('sim-marker','sim-paths'):
        cli(sys.executable,'scripts/retag.py',MAC,exe,'iossimulator',cli('xcrun','--sdk','iphonesimulator','--show-sdk-version'))
    if name=='mac-shim':cli(sys.executable,'scripts/paths.py',exe)
    if name=='sim-paths':
        changes=[]
        for lib in describe(exe)['libraries']:
            normalized=re.sub(r'\.framework/Versions/[^/]+/','.framework/',lib)
            if normalized!=lib:changes.extend(['-change',lib,normalized])
        cli('install_name_tool',*changes,exe)
    exe.chmod(0o755)
    cli('codesign','--force','--sign','-',dest)
    cli('codesign','--verify','--deep','--strict',dest)
    result=describe(exe)
    result.update(layout='flat' if flat else 'desktop',metadata=digest(info.read_bytes()),
        shim=digest((info.parent/'Frameworks/AppKitShim.framework/AppKitShim').read_bytes()))
    require(result['text']==digest(text_section(MAC.read_bytes())), 'changed instructions')
    return dest,result

def crash_summary(since):
    # Only whitelisted fields from MacProbe crash reports produced on this ephemeral runner.
    path=Path.home()/'Library/Logs/DiagnosticReports'
    if not path.exists():return []
    found=[]
    for entry in sorted(path.glob('MacProbe*.ips')):
        if entry.stat().st_mtime<since or entry.stat().st_size>8*1024*1024:continue
        try:
            raw=entry.read_text()
            head,body=raw.split('\n',1)
            data=json.loads(body)
            if data.get('procName')!='MacProbe':continue
            term=data.get('termination',{})
            evidence=json.dumps(term,ensure_ascii=False).lower()
            found.append(dict(pid=data.get('pid'),exception=data.get('exception',{}).get('type'),
                namespace=term.get('namespace'),code=term.get('code'),
                mentions=[key for key in ['appkit','foundation','library missing','library not loaded','incompatible platform',
                           'built for macos','wrong architecture','symbol not found','no such file','dyld_sim'] if key in evidence]))
        except (ValueError,OSError,AttributeError):continue
    return found
def interaction(device):
    script=Path('editor/project.rb').read_text().replace('../editor/EditorUI.swift','../host/ProbeUI.swift')
    Path('work/Probe.rb').write_text(script)
    cli('ruby','work/Probe.rb')
    with open('out/probe-ui.log','wb') as stream:
        p=subprocess.run(['xcodebuild','test','-project','work/EditorChecks.xcodeproj','-scheme','EditorChecks',
            '-destination','platform=iOS Simulator,id='+device,'-parallel-testing-enabled','NO','-derivedDataPath','work/Derived',
            '-only-testing:OrchidUITests/ProbeUI','-resultBundlePath','work/Probe.xcresult'],stdout=stream,stderr=subprocess.STDOUT,timeout=720)
    log=Path('out/probe-ui.log').read_text(errors='replace')
    print(log[-1800:],flush=True)
    require(not p.returncode and '** TEST SUCCEEDED **' in log, 'XCTest failed')
    item,_=query_container(device,ID,'data')
    require(item.returncode==0,'no data container')
    directory=Path(item.stdout.strip())
    require(directory.is_absolute() and device.lower() in str(directory).lower(),'unrelated test container')
    marker=(directory/'Documents/probe.txt').read_text()
    require(marker=='mouseDown 3','three touch events not confirmed in client')
    cli('xcrun','xcresulttool','export','attachments','--path','work/Probe.xcresult','--output-path','work/attachments')
    files=Path('work/attachments')
    for case in json.loads((files/'manifest.json').read_bytes()):
        for item in case.get('attachments',[]):
            if 'MacProbe-Three-Taps' in item.get('suggestedHumanReadableName',''):
                shutil.copyfile(files/item['exportedFileName'],'out/three-taps.png')
    require(Path('out/three-taps.png').stat().st_size>10000,'screenshot missing')
    return marker

def main():
    require(os.getenv('RUNNER_ENVIRONMENT')=='github-hosted','hosted Macs only')
    device,report=create()
    report.update(host=cli('xcodebuild','-version'),cases={})
    def save():Path('out/grid.json').write_text(json.dumps(report,indent=2)+'\n')
    try:
        cli('xcrun','simctl','bootstatus',device,'-b',timeout=410)
        # Wait for a real read-only SpringBoard interaction before the first launch.
        cli('xcrun','simctl','io',device,'screenshot','work/start.png',timeout=190)
        require(Path('work/start.png').stat().st_size>5000,'simulator did not render a frame')
        for name in CASES:
            if name!='converted':run('xcrun','simctl','uninstall',device,ID,timeout=100)
            log=Path('work',ID+'.stderr')
            if log.is_file():log.unlink()
            app,desc=make(name)
            start=time.time()
            result=perform(device,app,ID)
            report['cases'][name]=dict(binary=desc,observation=result)
            save()
            if name=='converted':
                require(result['windowCallback'],'first control failed')
                report['interaction']=interaction(device)
                save()
            elif result['launch']['status']==0 and not result.get('windowCallback'):
                time.sleep(3)
                pid=int(re.search(re.escape(ID)+r':\s+([0-9]+)',result['launch']['message'])[1])
                report['cases'][name]['diagnostics']=[s for s in crash_summary(start) if s['pid']==pid]
            save()
            require(124 not in (result['install']['status'],result['launch']['status']),'inconclusive timeout')
            print('MACPROBE_CONDITION',name,result['install']['status'],result['launch']['status'],result.get('windowCallback'),flush=True)
        print('MACPROBE_GRID_COMPLETE',report['platform'])
    finally:
        run('xcrun','simctl','shutdown',device)
        run('xcrun','simctl','delete',device)
if __name__=='__main__':main()
