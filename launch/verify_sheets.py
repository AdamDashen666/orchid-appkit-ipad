"""Check a self-authored launcher against the measured direct AppKit import set."""
from pathlib import Path
import hashlib,json,re,sys,zipfile,struct
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from windows_replay import text_section
from compare_signing import snapshot
from check_ipa import require
from retag import commands
def inspect(folder,images=None):
    def log(file):return (folder/file).read_text(encoding='utf-8')
    launcher=set(re.findall(r'(\S+) \(from AppKit\)',log('launcher-imports.txt')))
    needed={'_NSApplicationMain','_OBJC_CLASS_$_NSApplication','_OBJC_CLASS_$_NSAlert'}
    require(launcher==needed,'unexpected launcher names '+repr(launcher))
    kit=set(re.findall(r'(\S+) \(from AppKit\)',log('kit-imports.txt')))
    require(kit and not ((kit|launcher)-set(log('iphoneos-exports.txt').split())),'missing AppKit exports')
    if images:
        matches=[]
        for p in sorted(images.glob('*/49513384835/Xcode_*.json')):
            d=json.loads(p.read_bytes())
            require(set(d['allImages'][d['graphs']['main']['seed']]['appkit'])==launcher,'different measured launcher')
            matches.append(d['bundle']['CFBundleShortVersionString'])
        require(matches==['16.4','26.3','26.6','27.1','27.2'],'need five comparisons')
        print('APPKIT_NAME_SET_MATCH',matches)
    mac=log('mac-menu.log')
    for key in ('DESKTOP_SHEETS_PASS cancel open','ALERT_CLIENT_CALLBACK 1 1001 Kept current file',
                'ALERT_CLIENT_CALLBACK 2 1000 Distance.swift'):require(key in mac,key)
    for which,marker in [('sheetMissing','ALERT_SHEET_UNAVAILABLE'),('sheetPrincipal','ALERT_PRINCIPAL_REJECTED'),('sheet','ALERT_WINDOW_READY')]:
        text=log(which+'.log')
        require(marker in text and ('ALERT_WINDOW_READY' in text)==(which=='sheet'),'incorrect '+which)
    require('MENU_LOADED MainMenu' in log('sheet.log') and 'ALERT_LAUNCHER_PASS LocalStudioApplication' in log('sheet.log'),'incomplete launch')
    calls=log('sheet.log')
    if b'ALERT_NO_IMPLICIT_ACCEPT' in (folder/'kit-mac').read_bytes():
        require(calls.count('ORCHID_MODAL_UNSUPPORTED abort')==calls.count('ALERT_NO_IMPLICIT_ACCEPT -1001')==1 and
                calls.index('ORCHID_MODAL_UNSUPPORTED abort')<calls.index('ALERT_NO_IMPLICIT_ACCEPT -1001')<
                calls.index('ALERT_WINDOW_READY'),'synchronous fallback did not abort')
        print('SYNCHRONOUS_ALERT_REJECTED -1001')
    require('ALERT_TOUCH_PASS 1001 1000 1001' in log('ui.log') and '** TEST SUCCEEDED **' in log('ui.log'),'missing interaction')
    for image in ('Cancel-control','Open-control','Sheet-result','Preserve-control'):
        require((folder/(image+'.png')).stat().st_size>10000,'missing evidence')
    runtime=(folder/'StudioArchive-resign.ipa').is_file()
    ipa=folder/('StudioArchive-resign.ipa' if runtime else 'StudioSheets-resign.ipa')
    variants=['sheetMissing','sheetPrincipal','sheet']
    if (folder/'sheetSigned.log').exists():
        variants.append('sheetSigned')
        for path,types in [('mac-menu.log','Q Q'),('sheetSigned.log','q q'),('sheet.log','Q Q')]:
            records=re.findall(r'ALERT_STYLE_RESULT (\S \S \S \d)',log(path))
            require(records==[types+' Q 1'] and 'ALERT_WINDOW_READY' in log(path),'style metadata or values changed')
        require('ALERT_NO_IMPLICIT_ACCEPT -1001' in log('sheetSigned.log'),'invalid signed control')
        print('ALERT_STYLE_TRIAL_PASS Mac Q/Q, control q/q, corrected Q/Q, 3 values')
    if runtime:
        variants.append('sheetBroken')
        raw=(folder/'MainMenu.nib').read_bytes()
        require(raw.startswith(b'NIBArchive') and raw.count(b'openSample:')==1,'wrong compiled interface')
        require((folder/'Broken.nib').read_bytes()==raw.replace(b'openSample:',b'showSample:'),'negative input mismatch')
        require('RUNTIME_NIB_REJECTED' in log('sheetBroken.log') and 'ALERT_WINDOW_READY' not in log('sheetBroken.log'),'unapproved outlet accepted')
        require(f'RUNTIME_NIB_DECODED {len(raw)} File Open Sample Count Lines' in log('sheet.log'),'menu resources not read')
        require(f'RUNTIME_MENU_TABLE_PASS bytes={len(raw)} truncated={len(raw)} rejected=4 changedTitle=1' in log('runtime-parser.log'),'parser controls missing')
        with zipfile.ZipFile(ipa) as z:
            require(z.read('Payload/MacProbe.app/MainMenu.nib')==raw and not any(name.endswith('MainMenu.plist') for name in z.namelist()),'preprocessed archive')
        print('COMPILED_MENU_RUNTIME_PASS',hashlib.sha256(raw).hexdigest())
    snapshot(ipa)
    with zipfile.ZipFile(ipa) as archive:
        for name,part,leaf in [('launcher','sim','MacProbe'),('kit','kit','Frameworks/StudioKit.framework/StudioKit')]:
            before=(folder/(name+'-mac')).read_bytes()
            def check(raw,platform):
                require([struct.unpack_from('<I',raw,o+8)[0] for c,o,n in commands(raw) if c==0x32]==[platform],'wrong platform')
                require(text_section(raw)==text_section(before),'code section differs')
            check(before,1)
            check(archive.read('Payload/MacProbe.app/'+leaf),2)
            for variant in variants:
                check((folder/(variant+'-'+part)).read_bytes(),7)
            print('SHEETS_CODE_IDENTICAL',name,len(text_section(before)),hashlib.sha256(text_section(before)).hexdigest())
    print('SHEETS_VERIFIED',json.loads(log('selected.json')),len(kit),'StudioKit AppKit imports')
if __name__=='__main__':inspect(*map(Path,sys.argv[1:3]))
