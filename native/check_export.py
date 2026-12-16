"""Verify the two-entry IPA as exported by the iPad app, before any external signing."""
from pathlib import Path
import zipfile,sys,hashlib,stat,struct,plistlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from retag import commands
from check_ipa import require,parse_signature
from windows_replay import text_section
def check_export(archive,sim=False,product="Orchard"):
    with zipfile.ZipFile(archive) as z:
        root="Payload/"+product+".app/"
        require(z.namelist()==[root+"Info.plist",root+product],"unexpected generated IPA members")
        require(z.getinfo(root+product).file_size<=32*2**20 and z.getinfo(root+"Info.plist").file_size<65536,"unexpected size")
        require(z.testzip() is None,"corrupt generated application")
        mode=z.getinfo(root+product).external_attr>>16
        require(stat.S_ISREG(mode) and mode&0o777==0o755,"missing executable bit")
        info=plistlib.loads(z.read(root+"Info.plist"))
        require(info["CFBundleSupportedPlatforms"]==["iPhoneSimulator" if sim else "iPhoneOS"] and info["UIDeviceFamily"]==[2],"wrong bundle platform")
        bid="org.localtest.orchidchild"+("" if product=="Orchard" else "."+product.lower())
        require(info["CFBundleExecutable"]==product and info["CFBundleIdentifier"]==bid,"unexpected executable")
        b=z.read(root+product)
        require(struct.unpack_from("<I",b,12)[0]==2,"generated Mach-O is not executable")
        platform=None
        loads=[]
        signed=False
        for c,x,n in commands(b):
            if c==0x32:platform=struct.unpack_from('<II',b,x+8)
            if c in (12,0x80000018,0x8000001f,0x80000023):
                start=struct.unpack_from("<I",b,x+8)[0]
                loads.append(b[x+start:x+n].split(b'\0',1)[0].decode())
            if c==0x1d:
                ent,adhoc,cms,pages=parse_signature(b,*struct.unpack_from("<II",b,x+8))
                require(adhoc and not cms and not ent,"unexpected signature")
                signed=True
        require(signed,"expected local LLD ad-hoc signature")
        require(platform==(7 if sim else 2,17<<16),"invalid Mach-O platform")
        require("/System/Library/Frameworks/UIKit.framework/UIKit" in loads and all(s.startswith(("/System/Library/Frameworks/","/usr/lib/")) for s in loads),"unexpected loader commands")
        require(b"_main\0" in b,"missing entry")
        if product=="Orchard": require(b"_orchid_score\0" in b,"missing Swift calculation")
        if product=="Pulse":
            require(all(k in b for k in [b"_pulse_render\0",b"_pulse_percent\0",b"_pulse_text\0"]) and "/usr/lib/swift/libswiftCore.dylib" in loads,"missing Swift runtime, C or UIKit bridge")
        digest=hashlib.sha256(text_section(b)).hexdigest()
        print("EXPORTED_NATIVE_PASS",archive.name,"__text",digest,"frameworks",len(loads))
        return digest
if __name__=="__main__":
    root=Path(sys.argv[1])
    a,b=[check_export(root/("Orchard-%02d.ipa"%i)) for i in (1,2)]
    require(a==b,"repeated export machine code changed")
    check_export(root/"Orchard.sim.zip",True)
