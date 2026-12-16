"""Confirm the Mac client's code, UI controls, and dyld re-exports independently."""
from pathlib import Path
import sys,re,json,struct,plistlib,hashlib,zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from retag import commands
from windows_replay import text_section
from compare_signing import snapshot
from check_ipa import require
from runtime_log import check_runtime
def verify(d,rotate=True):
    def read(name):return (d/name).read_text(encoding='utf8')
    bindings=(d/'StudioInspector-resign.ipa').is_file()
    rich=bindings or (d/'StudioText-resign.ipa').is_file()
    app=d/('StudioInspector-resign.ipa' if bindings else 'StudioText-resign.ipa' if rich else 'StudioNavigator-resign.ipa')
    snapshot(app)
    with zipfile.ZipFile(app) as z:
        require(z.read('Payload/MacProbe.app/MacProbe')==(d/'iphoneos-MacProbe').read_bytes(),'different package executable')
        info=plistlib.loads(z.read('Payload/MacProbe.app/Info.plist'))
        require(info['CFBundleIdentifier']=='org.localtest.macprobe.'+('bindings' if bindings else 'rich' if rich else 'navigator'),'wrong bundle')
        if rotate:require(len(info.get('UISupportedInterfaceOrientations',[]))==4,'missing landscape support')
    original=(d/'Navigator-mac').read_bytes()
    source=text_section(original)
    imports=set(re.findall(r'(\S+) \(from AppKit\)',read('imports.txt')))
    frameworks=set(read('forwarded.txt').split())
    require((len(frameworks)>=21 if rich else len(frameworks)==7) and frameworks<=imports,'missing shared TextKit symbols')
    if rich:
        require({'_OBJC_METACLASS_$_NSLayoutManager','_OBJC_METACLASS_$_NSTextStorage','_NSRTFTextDocumentType','_NSUnderlineStyleAttributeName'}<=frameworks,'missing subclass or RTF dependencies')
    if bindings:
        require({'_OBJC_CLASS_$_NSArrayController','_OBJC_METACLASS_$_NSSegmentedControl','_NSTitleBinding',
                 '_NSValueBinding','_NSEnabledBinding','_NSHiddenBinding','_NSObservedObjectKey','_NSObservedKeyPathKey',
                 '_NSOptionsKey','_NSNullPlaceholderBindingOption'}<=imports,'expected Cocoa bindings')
    for name,platform in [('Navigator-mac',1),('iphoneos-MacProbe',2),('iphonesimulator-MacProbe',7)]:
        b=(d/name).read_bytes()
        require([struct.unpack_from('<I',b,x+8)[0] for c,x,n in commands(b) if c==0x32]==[platform],'unexpected OS')
        require(text_section(b)==source,'program instructions differ')
    for sdk in ['iphoneos','iphonesimulator']:
        names=set(read(sdk+'-exports.txt').split())
        require(imports<=names,'unresolved AppKit imports '+str(imports-names))
        forwarded=set(re.findall(r'\[re-export\]\s+(\S+)\s+\(from UIKit\)',read(sdk+'-dyld.txt')))
        require(forwarded==frameworks,'wrong UIKit re-exports')
    runs=[]
    for file in ('desktop.log','navigator.log'):
        s=read(file)
        if bindings:
            require('BINDING_INSPECTOR_PASS value title hidden enabled observe detach rebind sorted selection' in s and 'BINDING_FILTER_PASS 2 2 4' in s,'binding guards failed')
            require(re.findall(r'BOUND_FILTER (\d+) (\d+)',s)[:3]==[('1','2'),('2','2'),('0','4')],'wrong filter results')
        if rich:
            record=re.search(r'RICH_RANGE_PASS (\d+) -> (\d+) length (\d+) RTF (\d+)',s)
            require(record and int(record[1])-1==int(record[2]) and int(record[3])==3 and int(record[4])>20,'RTF and Unicode test')
            require('RICH_UNDO_PASS 250 375 250 375 250' in s,'undo test')
        geometry=re.search(r'NAV_TEXTKIT_PASS ([.0-9]+) x ([.0-9]+).*glyphs (\d+) -> (\d+)',s)
        require(geometry is not None,'no layout record')
        require(int(geometry[4])>int(geometry[3])>0 and 'NAV_OUTLINE_PASS rows=6 notifications=3 file=Water.swift' in s and 'NAV_FAIL' not in s,'control failure')
        check_runtime(s)
        runs.append(geometry.groups())
    require(runs[0][2:]==runs[1][2:],'glyph counts differ')
    require('Symbol not found' in read('notext.log') and any(sym in read('notext.log') for sym in frameworks),'no negative control')
    ui=read('ui.log')
    if rich:require('RICH_CONTROL_PASS 250 375 250 375 returned 375 undo' in ui and (d/'Rich-Edit.png').is_file(),'UI did not test history')
    if bindings:require('BINDING_INTERACTION_PASS 4 2 2 4 disabled enabled disabled' in ui and (d/'Filtered.png').is_file(),'UI binding failure')
    require('NAV_INTERACTION_PASS Water Support Canvas Sources Progress Controls Water' in ui and '** TEST SUCCEEDED **' in ui,'UI failure')
    if rotate:require('NAV_ROTATION_PASS' in ui and (d/'Portrait.png').is_file() and (d/'Controls.png').is_file(),'rotation not validated')
    print('NAVIGATOR_PASS',json.loads(read('selected.json')),len(imports),'imports',len(frameworks),'public UIKit forwards',
          len(source),'code bytes',hashlib.sha256(source).hexdigest(),'text metrics',runs,'rotated geometry checked',rotate)
if __name__=='__main__':verify(Path(sys.argv[1]),'--initial' not in sys.argv)
