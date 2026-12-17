"""Replay a system picker transfer and native child build against the editor it used."""
from pathlib import Path
import hashlib,json,sys,re,zipfile
if Path(__file__).parent.name=='handoff':
    root=Path(__file__).resolve().parents[2]
    sys.path[:0]=[str(root/'scripts'),str(root/'native')]
from check_export import check_export
from check_ipa import require
from compare_signing import snapshot
from windows_replay import text_section

def hashbytes(b):return hashlib.sha256(b).hexdigest()
def bootstrap_only(text):
    return ('Early unexpected exit, operation never finished bootstrapping' in text and
            'test runner crashed while preparing to run tests' in text and
            '** TEST FAILED **' in text and not any(k in text for k in
            ('Test Case ', 'Test case ', 'Test Suite ', 'testCopyEditBuild', 'HANDOFF_', 'FILES_', 'ORCHARD_EDIT_PASS',
             '** TEST SUCCEEDED **', 'XCTAssert', 'Executed 1 test')))

def ordered(text,markers):
    offset=0
    for key in markers:
        i=text.find(key,offset)
        require(i>=offset,'missing or reordered '+key)
        offset=i+len(key)

def check_import(seed,copy):
    name='DailyMeasure.swift'
    expected={name,'Field Notes/Score.swift','Field Notes/Excluded.swift','Field Notes/Window.m',
              'Field Notes/Orchard.xcodeproj/project.pbxproj',
              'Field Notes/Orchard.xcodeproj/xcshareddata/xcschemes/Orchard.xcscheme'}
    require(set(seed)==expected and all(re.fullmatch('[a-f0-9]{64}',v) for v in seed.values()),'unexpected source inventory')
    require(seed[name]==hashbytes(b'print(6 * 7)\n') and seed['Field Notes/Score.swift']=='dd8124786ee3cee26b6169142e50e9d8ac0d19dd0f11b04e19e9053c8abdeb9d','wrong seed')
    local={p:h for p,h in seed.items() if not p.endswith('.xcscheme')}
    local[name]=hashbytes(b'print(7 * 8)')
    require(copy==dict(original=seed,local=local),'documents changed outside the edited copy')

def inspect(folder,editor=None,emulate=False):
    def read(name):return (folder/name).read_text(encoding='utf-8',errors='replace')
    def load(name):return json.loads(read(name))
    selected=load('selected.json')
    require('iPad Pro' in selected['device'] and '(M4)' in selected['device'],'wrong simulator profile')
    hashes=read('simulator-sha256.txt')
    studio='OrchidPlan.framework/OrchidPlan' in hashes
    require(len(re.findall(r'^[0-9a-f]{64}  work/.*$',hashes,re.M))==(6 if studio else 5),'missing binary fingerprints')
    if studio:
        sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
        from studio_records import check as validate_studio
        require(validate_studio(folder,True)==(1,2),'external project service audit')
    if editor is not None:
        require(hashes==(editor/'simulator-sha256.txt').read_text(encoding='utf8'),'different editor')
    log=read('handoff.log')
    ui=read('HandoffUI.log')
    restart='HANDOFF_RUNNER_RESTART empty-documents no-test-start'
    if (folder/'HandoffUI-bootstrap.log').is_file():
        require(bootstrap_only(read('HandoffUI-bootstrap.log')) and log.count(restart)==1,
                'invalid runner recovery')
        ordered(log,[restart,'HANDOFF_COPY_EDIT_PASS','HANDOFF_VERIFIED'])
    else:require(restart not in log,'missing startup failure evidence')
    if int(selected['platform'].split('.')[0])>=27:
        ordered(ui,['FILES_EXPORT_PANEL','FILES_EXPORT_COPIES Saved 2','FILES_SELECT DailyMeasure'])
    child=read('RebuiltChildUI.log')
    events=read('events.log')
    require(re.search(r'^HANDOFF_SAME_EDITOR (?:2[0-9]|[3-9][0-9]) [a-f0-9]{64}$',log,re.M),'unknown input archive')
    ordered(log,['INSTALL_OWN_CONFIRMED org.localtest.orchidorigin 1 ',
                 'INSTALL_OWN_CONFIRMED org.localtest.orchideditor '+('4 ' if studio else '3 ')+hashes.split()[0],
                 'HANDOFF_ISOLATED 6 5','INSTALL_OWN_CONFIRMED org.localtest.orchidchild 1 ','HANDOFF_VERIFIED'])
    ordered(ui,['FILES_SELECT DailyMeasure','HANDOFF_COPY_EDIT_PASS 42 56','FILES_SELECT Field Notes',
                'HANDOFF_PROJECT_BUILD_PASS Orchard-01','HANDOFF_REOPEN_PASS','Executed 1 test, with 0 failures','** TEST SUCCEEDED **'])
    ordered(child,['ORCHARD_EDIT_PASS 45 52 45','Executed 1 test, with 0 failures','** TEST EXECUTE SUCCEEDED **'])
    require('** TEST FAILED **' not in ui+child and '** TEST EXECUTE FAILED **' not in child,'failed unit test')
    ordered(events,['ORCHID_OPEN_PRESENTED 1 0','ORCHID_OPEN_PICK_COUNT 1','ORCHID_OPEN_REPLY 1','ORCHID_PANEL_RESPONSE 1',
                    'ORCHID_COORDINATED_IMPORT folder=0','success=1','已导入副本 · Import-01',
                    'ORCHID result run ok=1','ORCHID result run ok=1','ORCHID_OPEN_PRESENTED 0 1',
                    'ORCHID_OPEN_PICK_COUNT 1','ORCHID_OPEN_REPLY 1','ORCHID_PANEL_RESPONSE 1',
                    'ORCHID_COORDINATED_IMPORT folder=1','success=1','已导入副本 · Import-02',
                    'ORCHID_NATIVE_RESULT Orchard-01.ipa','IPA 已导出'])
    require(events.count('ORCHID_OPEN_REPLY ')==2 and events.count('ORCHID result run ok=1')==2,'extra responses')
    check_import(load('seed.json'),load('copy.json'))
    for name in ['Owner','Source-browser','Source-opened','Before-edit','Source-edited','Project-browser','Project-opened',
                 'Project-built','Source-reopened','Updated-52']:
        data=(folder/(name+'.png')).read_bytes()
        require(data.startswith(b'\x89PNG\r\n\x1a\n') and len(data)>15000,'missing screen '+name)
    device=folder/'Orchard-01.ipa'
    control=folder/'Orchard-01.sim.zip'
    repack=folder/'Imported-resign.ipa'
    device_text=check_export(device)
    sim_text=check_export(control,True)
    snapshot(repack)
    with zipfile.ZipFile(repack) as app:
        require(hashbytes(text_section(app.read('Payload/Orchard.app/Orchard')))==device_text,'changed code in repack')
    if editor is not None and (editor/'Orchard-03.ipa').exists():
        require(device_text==check_export(editor/'Orchard-03.ipa')!=check_export(editor/'Orchard-01.ipa'),'changed input ignored')
    if emulate:
        from arm64_math import check
        results=[check(file,'Orchard',True) for file in [device,control,repack]]
        require([s['platform'] for s in results]==[2,7,2],'target mismatch')
        print('HANDOFF_ARITHMETIC',sum(len(s['cases']) for s in results))
    print('HANDOFF_REPLAY_PASS',selected,device_text,sim_text)
if __name__=='__main__':inspect(Path(sys.argv[1]),Path(sys.argv[2]),'--emulate' in sys.argv)
