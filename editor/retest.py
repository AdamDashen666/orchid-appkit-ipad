"""Compare independently executed simulator workloads from one signed test app."""
import os,sys,json,zipfile,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'native'))
from check_export import check_export
from runtime_log import check_runtime
def check(folder,reference=None):
    def read(k):return (folder/k).read_text(encoding='utf-8')
    selected=json.loads(read('selected.json'))
    assert 'iPad Pro' in selected['device'] and '(M4)' in selected['device']
    if size:=os.environ.get('ORCHID_M4_INCHES'):assert size+'-inch' in selected['device']
    if version:=os.environ.get('ORCHID_RUNTIME'):assert version==selected['runtime']
    assert 'ORCHID READY' in read('start.stderr')
    if 'ORCHID_CLOSE_SHEET_PASS' in read('ui.log') or (reference and (reference/'Save-Copy.png').exists()):
        assert read('ui.log').count('ORCHID_CLOSE_SHEET_PASS')==1
        assert read('Draft-03.swift')=='let left = 1' and read('Draft-04.swift')=='let right = 2'
        for item in ['Keep-Changes','Save-Copy','Components']:
            pic=(folder/(item+'.png')).read_bytes()
            assert pic.startswith(b'\x89PNG\r\n\x1a\n') and len(pic)>12000,item
        print('ASYNC_CLOSE_CONFIRMED',selected)
    if 'ORCHID_COMPONENTS_PASS' in read('ui.log') or (reference and (reference/'component-reference.json').exists()):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
        from verify_components import replay
        replay(folder,reference)
    if 'OrchidPlan.framework/OrchidPlan' in read('simulator-sha256.txt'):
        from studio_records import check as verify_studio
        print('STUDIO_REPLAY',verify_studio(folder))
        for marker in ['ORCHID_STUDIO_PASS Orchard','ORCHID_STUDIO_ERROR_PASS Orchard','ORCHID_STUDIO_PASS Pulse']:
            assert marker in read('ui.log'),marker
    check_runtime(read('start.stderr'))
    for marker in ('UI','SYNC','NATIVE','PULSE','RECOVERY','SOURCEKIT','TESTING','STOP','FOUNDATION','EXPORT','NATIVE_DIAGNOSTIC'):
        assert 'ORCHID_'+marker+'_PASS' in read('ui.log'),marker
    for file in ('ui.log','child-ui.log','rebuilt-ui.log'):
        log=read(file)
        assert 'Executed 1 test, with 0 failures' in log and ('** TEST SUCCEEDED **' in log or '** TEST EXECUTE SUCCEEDED **' in log),file
    for key,bundle in [('ORCHARD','orchardreference'),('ORCHARD','orchidchild'),('PULSE','pulsereference'),('PULSE','orchidchild.pulse')]:
        expected='42 49 42 35 42' if key=='ORCHARD' else '750 1000 0 0 250'
        assert key+'_INTERACTION_PASS org.localtest.'+bundle+' '+expected in read('child-ui.log')
    assert 'ORCHARD_EDIT_PASS 45 52 45' in read('rebuilt-ui.log')
    assert 'EXPORTED_WASI_PASS' in read('export-replay.log')
    assert 'PULSE_LAUNCH_PASS' in read('pulse-tests.log')
    if (folder/'Orchard-04.ipa').exists() or 'ORCHID_WORKSPACE_PASS' in read('ui.log'):
        assert 'ORCHID_WORKSPACE_PASS TrailStats 42 Orchard-04' in read('ui.log')
        assert check_export(folder/'Orchard-04.ipa')==check_export(folder/'Orchard-01.ipa')
        assert 'CONSOLE Total: 42 km' in read('ui.log')
        if reference:assert check_export(reference/'Orchard-04.ipa')==check_export(folder/'Orchard-04.ipa')
        print("WORKSPACE_MEMBERS_CONFIRMED",selected)
    if (folder/'File-Tree.png').is_file() or 'ORCHID_FILE_TREE_PASS' in read('ui.log') or (reference and (reference/'File-Tree.png').is_file()):
        assert 'ORCHID_FILE_TREE_PASS' in read('ui.log') and 'ORCHID_TREE_DIRTY_PASS' in read('ui.log')
        assert all((folder/(image+'.png')).stat().st_size>10000 for image in ('File-Tree','File-Filter'))
        print('ORCHID_TREE_CONFIRMED',selected)
    if (folder/'Pick-One.png').is_file() or 'ORCHID_IMPORT_DIRTY_PASS' in read('ui.log'):
        assert 'ORCHID_IMPORT_CANCEL_PASS' in read('ui.log') and 'ORCHID_IMPORT_DIRTY_PASS' in read('ui.log')
        assert all((folder/(image+'.png')).stat().st_size>10000 for image in ('Pick-One','Pick-Folder'))
        print('ORCHID_IMPORT_CONTROLS_CONFIRMED',selected)
    if reference:
        assert (reference/'simulator-sha256.txt').read_bytes()==(folder/'simulator-sha256.txt').read_bytes()
        assert (reference/'TrailStats-01.wasm').read_bytes()==(folder/'TrailStats-01.wasm').read_bytes()
        assert read('identity.log').count(': OK')==(6 if 'OrchidPlan.framework/OrchidPlan' in read('simulator-sha256.txt') else 5)
        for name in ('Orchard-01.ipa','Orchard-02.ipa','Orchard-03.ipa','Pulse-01.ipa'):
            product=name.split('-')[0]
            assert check_export(folder/name,False,product)==check_export(reference/name,False,product)
        print("SAME_SIMULATOR_PROGRAM_AND_OUTPUTS",selected)
    print("M4_SIMULATOR_RETEST_PASS",selected)
if __name__=='__main__':check(*map(Path,sys.argv[1:3]))
