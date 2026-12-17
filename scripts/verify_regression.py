"""Recheck the original Pulse failures and two independent tests of the rejected trial."""
import argparse,hashlib,subprocess,sys,tempfile
from pathlib import Path
from verify_components import verify,load as read
from verify_studio_delivery import require,digest,load
from windows_replay import text_section
ROOT=Path(__file__).resolve().parents[1]
TRIAL='50127148935'
INPUT='9106da81e928cfbbbd5840c797f12824a59ff543ae6982cd96bab6ee76103527'
def trial(ev):
    first=ev/'Regression'
    source=first/'AppKitShim-trial.bin'
    table=read(first/'component-reference.json')
    actual=table['report']
    require(actual['build']=='27' and actual['target']=='simulator' and
            digest(source)==table['hashes']['AppKitShim'] and actual['components']['AppKitShim']['text']==
            hashlib.sha256(text_section(source.read_bytes())).hexdigest(),'different trial')
    require((first/'console-tests.txt').read_text().strip()=='CONSOLE_DIAGNOSTICS_PASS 20','wrong previous test count')
    for folder,runtime,size in [(first,'26.2','11-inch'),(first/'Repeat-26.5','26.5','13-inch')]:
        profile=read(folder/'selected.json')
        log=(folder/'ui.log').read_text(encoding='utf8')
        require(size in profile['device'] and '(M4)' in profile['device'] and runtime==profile['runtime'],'different failed device')
        require(log.count('XCTAssertFalse failed')==1 and 'Executed 1 test, with 1 failure' in log and
                'ORCHID_STUDIO_PASS Pulse' in log and 'Pulse-01.ipa' in log and 'ORCHID_PULSE_CONSOLE_PASS' not in log
                and 'CoreText note: Client requested name ".PingFangUITextSC-Regular"' in log and
                'All syarm64-apple-ios17.0-simulator' in log,'different failure')
        require(table==read(folder/'component-reference.json') and
                digest(folder/'simulator-sha256.txt')==digest(first/'simulator-sha256.txt'),'different trial inputs')
        verify(read(folder/'components.json'),actual)
    require((first/'Repeat-26.5/tar-sha256.txt').read_text().split()[0]==INPUT,'different replay')
    messages=first/'Messages-xcode-27'
    files=first/'Import-xcode-27'
    m=load(messages/'messages.json')
    require(m['tar']==INPUT and m['editorRun']==TRIAL and m['image']==digest(source)
        and 'HANDOFF_SAME_EDITOR 27 '+INPUT in (files/'handoff.log').read_text(encoding='utf8').splitlines(),
        'mixed test archives')
    def run(script,*args):
        subprocess.run([sys.executable,'-X','utf8','-B',ROOT/script,*args],check=True,cwd=ROOT)
    with tempfile.TemporaryDirectory(prefix='Orchid-trial-') as tmp:
        out=Path(tmp)/'trial.csv'
        run('host/verify_messages.py',messages,'--original',ev/'Xcode','--csv',out)
        require(digest(out)==digest(messages/'messages.csv'),'trial method results')
    run('editor/handoff/verify_handoff.py',files,first)
    print('PULSE_BEFORE_PASS 2 failures, independent method and import checks completed')
    return actual
def after(ev,before):
    update=ev/'Update'
    require((update/'Editor/console-tests.txt').read_text().strip()=='CONSOLE_DIAGNOSTICS_PASS 30',
            'full console tests missing')
    for name in ('Editor','Retest-26.5'):
        folder=update/name
        log=(folder/'ui.log').read_text(encoding='utf8')
        require(log.count('ORCHID_PULSE_CONSOLE_PASS')==1 and 'XCTAssertFalse failed' not in log and
                'ORCHID_PULSE_PASS' in log,'console replay failed')
        updated=read(folder/'components.json')
        require(updated['build']==before['build'] and updated['specs']==before['specs'] and
                {name for name,record in before['components'].items() if updated['components'][name]!=record}=={'AppKitShim'},
                'unexpected trial-to-final code changes')
    for name in ['Orchard-01.ipa','Orchard-01.sim.zip']:
        require(digest(update/'Import-xcode-27'/name)==digest(ev/'Regression/Import-xcode-27'/name),'different import export')
    require(digest(update/'Messages-xcode-27/messages.csv')==digest(ev/'Regression/Messages-xcode-27/messages.csv'),
            'different method types in console-only change')
    print('PULSE_AFTER_PASS 2 corrected platforms')
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence',type=Path)
    parser.add_argument('--before-only',action='store_true')
    args=parser.parse_args()
    ev=args.evidence.resolve()
    initial=trial(ev)
    if not args.before_only:after(ev,initial)
