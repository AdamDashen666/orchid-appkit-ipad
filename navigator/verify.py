"""Confirm the Mac client's code, UI controls, and dyld re-exports independently."""
from pathlib import Path
import sys,re,json,struct,plistlib,hashlib,zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from retag import commands
from windows_replay import text_section
from compare_signing import snapshot
from check_ipa import require
def verify(d,rotate=True):
    def read(name):return (d/name).read_text(encoding='utf8')
    app=d/'StudioNavigator-resign.ipa'
    snapshot(app)
    with zipfile.ZipFile(app) as z:
        require(z.read('Payload/MacProbe.app/MacProbe')==(d/'iphoneos-MacProbe').read_bytes(),'different package executable')
        info=plistlib.loads(z.read('Payload/MacProbe.app/Info.plist'))
        require(info['CFBundleIdentifier']=='org.localtest.macprobe.navigator','wrong bundle')
        if rotate:require(len(info.get('UISupportedInterfaceOrientations',[]))==4,'missing landscape support')
    original=(d/'Navigator-mac').read_bytes()
    source=text_section(original)
    imports=set(re.findall(r'(\S+) \(from AppKit\)',read('imports.txt')))
    frameworks=set(read('forwarded.txt').split())
    require(len(frameworks)==7 and frameworks<=imports,'missing shared TextKit symbols')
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
        geometry=re.search(r'NAV_TEXTKIT_PASS ([.0-9]+) x ([.0-9]+).*glyphs (\d+) -> (\d+)',s)
        require(geometry is not None,'no layout record')
        require(int(geometry[4])>int(geometry[3])>0 and 'NAV_OUTLINE_PASS rows=6 notifications=3 file=Water.swift' in s and 'NAV_FAIL' not in s,'control failure')
        require('implemented in both' not in s and 'unrecognized selector' not in s,'duplicated class or missing selector')
        runs.append(geometry.groups())
    require(runs[0][2:]==runs[1][2:],'glyph counts differ')
    require('Symbol not found' in read('notext.log') and any(sym in read('notext.log') for sym in frameworks),'no negative control')
    ui=read('ui.log')
    require('NAV_INTERACTION_PASS Water Support Canvas Sources Progress Controls Water' in ui and '** TEST SUCCEEDED **' in ui,'UI failure')
    if rotate:require('NAV_ROTATION_PASS' in ui and (d/'Portrait.png').is_file() and (d/'Controls.png').is_file(),'rotation not validated')
    print('NAVIGATOR_PASS',json.loads(read('selected.json')),len(imports),'imports',len(frameworks),'public UIKit forwards',
          len(source),'code bytes',hashlib.sha256(source).hexdigest(),'text metrics',runs,'rotated geometry checked',rotate)
if __name__=='__main__':verify(Path(sys.argv[1]),'--initial' not in sys.argv)
