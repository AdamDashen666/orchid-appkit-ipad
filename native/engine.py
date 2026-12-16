"""Acquire only the pinned, open source XTool compiler library. No SDK extraction."""
import hashlib,sys,zipfile,plistlib,struct,urllib.request,os,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from retag import commands
from engine_inspect import inspect as verify_abi
PIN="a75d464e0d5e80d47c9086bc243d527d5e0c2b9c"
NAME="libXToolCompilerEngine.dylib"
ZIP="663ad43bd7084c6db5ca8b63a37d9a283a7934cae35e498e81caaad7246189d8"
DIGEST="5a5d08891aa712661eb602296e4d64acb41b67c0bbccb12c2cd9d9ab186aabfa"
URL=f"https://raw.githubusercontent.com/hazerbvisor/xtool-ipadOS-port/{PIN}/Artifacts/compiler-engine/{NAME}.zip"

def digest(b):return hashlib.sha256(b).hexdigest()
def check(test,message):
    if not test: raise ValueError(message)
def engine(p):
    if not p.is_file():
        p.parent.mkdir(parents=True,exist_ok=True)
        for i in range(3):
            try:
                with urllib.request.urlopen(URL,timeout=90) as r: data=r.read(53000000)
                check(digest(data)==ZIP,"compiler archive checksum")
                p.write_bytes(data)
                break
            except Exception:
                if i==2:raise
                time.sleep(3)
    check(digest(p.read_bytes())==ZIP,"unexpected compiler archive")
    with zipfile.ZipFile(p) as z:
        check(z.namelist()==[NAME] and z.getinfo(NAME).file_size==159198544,"unexpected archive members")
        b=bytearray(z.read(NAME))
    check(digest(b)==DIGEST,"unexpected compiler library")
    print("VERIFIED PINNED ENGINE",verify_abi(b))
    return b
def from_source(p,expected):
    # Only use an explicitly identified and reviewed local result. Never fall
    # back to a prebuilt download when the independent build was requested.
    check(p.is_file() and p.stat().st_size<170000000,"source archive missing or too large")
    check(len(expected)==64 and set(expected)<=set('0123456789abcdef'),"invalid source digest")
    check(expected!=DIGEST,"known prebuilt engine cannot be presented as a new source result")
    with zipfile.ZipFile(p) as z:
        check(z.namelist()==[NAME] and 0<z.getinfo(NAME).file_size<280000000,"unexpected source archive")
        b=bytearray(z.read(NAME))
    check(digest(b)==expected,"source engine checksum")
    print("VERIFIED LOCAL ENGINE",verify_abi(b))
    return b
def prepare(sdk,folder,path):
    assert sdk in ("iphoneos","iphonesimulator")
    sim=sdk=="iphonesimulator"
    source=os.environ.get('ORCHID_SOURCE_ENGINE')
    expected=os.environ.get('ORCHID_SOURCE_SHA256')
    check(bool(source)==bool(expected),'provide both source engine and digest')
    b=from_source(Path(source),expected) if source else engine(path)
    [pos]=[x for c,x,n in commands(b) if c==0x32]
    check(struct.unpack_from("<II",b,pos+8)==(2,16<<16),"wrong compiler platform")
    if sim:struct.pack_into("<I",b,pos+8,7)
    folder.mkdir(parents=True,exist_ok=True)
    (folder/"OrcCC").write_bytes(b)
    bid="org.localtest.orchideditor.orccc" if "Orchid.app" in folder.parts else "org.localtest.orchidnative.orccc"
    info=dict(CFBundleExecutable="OrcCC",CFBundleIdentifier=bid,
              CFBundleName="OrcCC",CFBundlePackageType="FMWK",CFBundleVersion="1",
              CFBundleShortVersionString="1.0",MinimumOSVersion="16.0",
              CFBundleSupportedPlatforms=["iPhoneSimulator" if sim else "iPhoneOS"])
    (folder/"Info.plist").write_bytes(plistlib.dumps(info))
    print("Compiler prepared",sdk,digest(b))
if __name__=="__main__":
    prepare(sys.argv[1],Path(sys.argv[2]),Path(os.environ.get("ORCHID_ENGINE_ZIP","work/engine/"+NAME+".zip")))
