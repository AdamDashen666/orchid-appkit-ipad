"""Install only our own Ink client into a new temporary M4 simulator."""
from pathlib import Path
import hashlib,json,os,shutil,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'host'))
from install import cli,create,query_container,require,run
from install_test import install_own

def main():
    require(os.getenv('RUNNER_ENVIRONMENT')=='github-hosted' and cli('uname','-m')=='arm64','hosted Mac only')
    folder=Path('out')
    bid='org.localtest.orchidink'
    device,meta=create()
    try:
        print('INK_SIMULATOR',meta,flush=True)
        (folder/'selected.json').write_text(json.dumps(meta,sort_keys=True)+'\n')
        cli('xcrun','simctl','bootstatus',device,'-b',timeout=570)
        install_own(device,Path('work/iphonesimulator/Payload/MacProbe.app'))
        log=(folder/'mobile.log').resolve()
        cli('xcrun','simctl','launch','--stderr='+str(log),device,bid,timeout=180)
        for _ in range(135):
            if log.is_file() and (b'INK_DISPLAY 42' in log.read_bytes() or b'INK_CALLBACK_FAILED' in log.read_bytes()):break
            time.sleep(0.5)
        if log.exists():
            for line in log.read_text(encoding='utf8',errors='replace').splitlines():
                if 'INK_' in line:print(line,flush=True)
        require(log.is_file() and b'INK_DISPLAY 42' in log.read_bytes(),'first paint failed')
        cli('xcrun','simctl','terminate',device,bid,timeout=120)
        cmd=['xcodebuild','test','-project','work/EditorChecks.xcodeproj','-scheme','EditorChecks',
             '-destination','platform=iOS Simulator,id='+device,'-derivedDataPath','work/Derived',
             '-parallel-testing-enabled','NO','-only-testing:OrchidUITests/InkUI',
             '-resultBundlePath','work/Ink.xcresult']
        with (folder/'ui.log').open('wb')as f:
            result=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,timeout=1000)
        trace=(folder/'ui.log').read_text(encoding='utf8',errors='replace').splitlines()
        print('\n'.join(trace[-42:]),flush=True)
        dest=Path('work/ink-screens')
        if Path('work/Ink.xcresult').exists():
            cli('xcrun','xcresulttool','export','attachments','--path','work/Ink.xcresult','--output-path',dest,timeout=140)
            for case in json.loads((dest/'manifest.json').read_bytes()):
                for item in case.get('attachments',[]):
                    for name in ['Ink-start','Ink-advance','Ink-reset']:
                        if name not in item.get('suggestedHumanReadableName',''):continue
                        origin=dest/item['exportedFileName']
                        require(origin.resolve().parent==dest.resolve() and origin.is_file(),'unexpected attachment file')
                        shutil.copyfile(origin,folder/(name+'.png'))
        raw,state=query_container(device,bid,'data')
        require(state['status']==0,'no client documents')
        home=Path(raw.stdout.strip()).resolve()
        docs=home/'Documents'
        require(device.casefold() in str(home).casefold() and docs.resolve().parent==home,'not our app documents')
        for key in ['Ink-42.json','Ink-49.json','Ink-42.rgba','Ink-49.rgba','Ink-steps.json']:
            src=docs/key
            if src.exists():
                require(src.is_file() and src.resolve().parent==docs and src.stat().st_size<1500000,'unexpected document')
                shutil.copyfile(src,folder/'mobile'/key)
        require(result.returncode==0 and [r for r in trace if r.startswith('INK_UI_PASS ')]==
                ['INK_UI_PASS 42 Ink-start','INK_UI_PASS 49 Ink-advance','INK_UI_PASS 42 Ink-reset'],'Ink UI failed')
        require(json.loads((folder/'mobile/Ink-steps.json').read_bytes())==[42,49,42],'different touch trace')
        for km in ['42','49']:
            name='Ink-'+km
            desktop,mobile=[json.loads((folder/base/(name+'.json')).read_bytes()) for base in ('desktop','mobile')]
            for field in ('abi','type','open','closed','elements'):
                if desktop[field]!=mobile[field]:print('INK_COMPARE',field,desktop[field],mobile[field],flush=True)
            left,right=[(folder/base/(name+'.rgba')).read_bytes() for base in ('desktop','mobile')]
            require(len(left)==len(right)==800*336*4,'incorrect buffer')
            print('INK_PIXELS',km,hashlib.sha256(left).hexdigest(),hashlib.sha256(right).hexdigest(),
                  sum(left[i:i+4]!=right[i:i+4]for i in range(0,len(left),4)),flush=True)
            require(desktop==mobile,'mobile path or method metadata differs from native AppKit')
            require(left==right,'mobile pixels differ from native AppKit')
        print('INK_INTERACTION_COMPLETE',flush=True)
    finally:
        run('xcrun','simctl','shutdown',device,timeout=180)
        cli('xcrun','simctl','delete',device,timeout=180)
        print('INK_DISPOSED',flush=True)

if __name__=='__main__':main()
