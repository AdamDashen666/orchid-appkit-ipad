"""Replay the independent AppKit / iPad document-picker tests on Windows or Mac."""
from pathlib import Path
import hashlib, json, plistlib, re, struct, sys, zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from windows_replay import text_section
from compare_signing import snapshot
from check_ipa import require
from retag import commands

def inspect(folder):
    def read(name):return (folder/name).read_text(encoding='utf-8')
    def match(sequence,log):
        start=0
        for marker in sequence:
            position=log.find(marker,start)
            require(position>=start,'missing or reordered '+marker)
            start=position+len(marker)
    info=json.loads(read('selected.json'))
    require('iPad Pro' in info['device'] and '(M4)' in info['device'],'wrong model')
    require('FILES_MAC_CONFIGURATION_PASS' in read('configuration.log'),'desktop configuration')
    ui=read('ui.log')
    if int(info['platform'].split('.')[0])>=27:
        match(['FILES_EXPORT_PANEL','FILES_EXPORT_COPIES Saved 2','FILES_CROSS_APP_FIXTURE'],ui)
        require((folder/'Files-export-done.png').stat().st_size>10000,'no export panel evidence')
    match(['FILES_CROSS_APP_FIXTURE','FILES_STATE Ready','FILES_STATE Cancelled','FILES_STATE Cancelled',
           'FILES_CANCEL_PASS','FILES_SELECT Distance','FILES_STATE Copied','FILES_STATE Cancelled',
           'FILES_COPY_AND_CANCEL_PASS','FILES_SELECT Field Notes','FILES_STATE Copied','FILES_FOLDER_COPY_PASS',
           'Executed 1 test, with 0 failures','** TEST SUCCEEDED **'],ui)
    require('** TEST FAILED **' not in ui and 'STUDIO_FILES_PASS' in read('files.log'),'XCTest result')
    log=read('files-events.log')
    expected=[]
    for n,(kind,reply) in enumerate([(0,0),(1,0),(0,1),(1,0),(1,1)],1):
        expected.extend([f'ORCHID_OPEN_PRESENTED {1-kind} {kind}',
            'ORCHID_OPEN_PICK_COUNT 1' if reply else 'ORCHID_OPEN_CANCELLED',
            f'ORCHID_OPEN_REPLY {reply}',f'ORCHID_PANEL_RESPONSE {reply}'])
        if reply:
            m=re.search(rf'ORCHID_COORDINATED_IMPORT folder={kind} scope=[01] success=1',log)
            require(m is not None,'coordinated copy not observed')
            expected.append(m.group(0))
        expected.append(f"FILES_RETURN {n} {kind} "+('Copied' if reply else 'Cancelled'))
    match(expected,log)
    require(log.count('FILES_RETURN ')==5 and log.count('ORCHID_OPEN_REPLY ')==5,'extra picker reply')
    expected=hashlib.sha256(b'print(6 * 7)\n').hexdigest()
    names=['Examples/Distance.swift','Examples/Field Notes/main.swift','Import-01/Distance.swift','Import-02/main.swift']
    require(json.loads(read('observed.json'))==dict.fromkeys(names,expected),'imported content differs')
    for name in ['file','folder','select','source','open','preserve','project','result','folder-open','copied']:
        image=(folder/('Files-'+name+'.png')).read_bytes()
        require(len(image)>10000 and image.startswith(b'\x89PNG\r\n\x1a\n'),'missing screenshot '+name)
    needs=set(re.findall(r'(\S+) \(from AppKit\)',read('mac-imports.txt')))
    require('_OBJC_CLASS_$_NSOpenPanel' in needs and '_NSApp' in needs,'not an AppKit application')
    for platform in ['iphoneos','iphonesimulator']:
        require(not (needs-set(read(platform+'-exports.txt').split())),'missing AppKit names')
        require('@rpath/AppKitShim.framework/AppKitShim' in read(platform+'-load.txt'),'missing shim dependency')
    original=(folder/'Files-mac').read_bytes()
    ipa=folder/'StudioFiles-resign.ipa'
    snapshot(ipa)
    with zipfile.ZipFile(ipa) as z:
        device=z.read('Payload/MacProbe.app/MacProbe')
        bundle=plistlib.loads(z.read('Payload/MacProbe.app/Info.plist'))
        require(bundle['CFBundleIdentifier']=='org.localtest.macprobe.files','unexpected app ID')
    for raw,platform in [(original,1),(device,2),((folder/'Files-sim').read_bytes(),7)]:
        require([struct.unpack_from('<I',raw,o+8)[0] for c,o,n in commands(raw) if c==0x32]==[platform],'wrong platform')
        require(text_section(raw)==text_section(original),'code section differs')
    print('FILES_VERIFIED',info,len(needs),'AppKit imports',len(text_section(device)),'text bytes',expected)
if __name__=='__main__':inspect(Path(sys.argv[1]))
