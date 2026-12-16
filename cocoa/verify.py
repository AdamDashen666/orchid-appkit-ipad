"""Check an unchanged Mac Swift text section and inspect the actual AppKit Swift imports."""
from pathlib import Path
import sys,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from check_ipa import require
from windows_replay import text_section
import re
def check(directory):
    source=text_section((directory/'Swift-mac').read_bytes())
    for sdk in ('iphoneos','iphonesimulator'):
        target=text_section((directory/(sdk+'-MacProbe')).read_bytes())
        require(source and source==target,"executable code changed")
        imports=(directory/(sdk+'-symbols.txt')).read_text()
        expected=set(re.findall(r"(\S+) \(from AppKitShim\)",imports))
        overlay=[e for e in expected if 'IndexPathV6AppKit' in e]
        require(len(overlay)==3,'expected all three Swift IndexPath extension calls')
        exported=set((directory/(sdk+'-exports.txt')).read_text().split())
        require({'_OBJC_CLASS_$_StudioFont','_OBJC_CLASS_$_StudioColor'}.issubset(exported),'missing unique runtime classes')
        print('APPKIT_SWIFT_SYMBOLS',len(expected),sorted(expected),flush=True)
        require(not(expected-exported),'missing '+str(expected-exported))
    print('SWIFT_MAC_CODE_MATCH',len(source),hashlib.sha256(source).hexdigest())
    if (directory/"ui.log").exists():
        startup=(directory/"swift.log").read_text()
        require("STUDIO_SWIFT_READY" in startup and "implemented in both" not in startup,"startup failed or duplicate runtime classes")
        require("IndexPathV6AppKit" in (directory/"missing.log").read_text(),"missing negative control")
        require("SWIFT_TOUCH_PASS" in (directory/"ui.log").read_text(),"touch test missing")
if __name__=='__main__':check(Path(sys.argv[1]))
