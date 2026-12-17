"""Replay the lab probe's or Orchid's Mach-O conversion without macOS tools.
Compare loader commands to the cloud result. No signing keys needed."""
import copy,sys,zipfile,struct,re,hashlib,subprocess,shutil
from pathlib import Path
from retag import commands
from check_ipa import check,require
def rebuild(b):
    new=[]
    old=struct.unpack_from("<I",b,20)[0]
    for c,o,l in commands(b):
        cmd=b[o:o+l]
        if c in (12,0x80000018,0x8000001F,0x80000023):
            at=struct.unpack_from("<I",cmd,8)[0]
            name=cmd[at:].split(b"\0")[0].decode()
            updated=re.sub(r"\.framework/Versions/[^/]+/",".framework/",name)
            if updated.endswith("AppKit.framework/AppKit"):updated="@rpath/AppKitShim.framework/AppKitShim"
            if updated!=name:
                print(name,"=>",updated)
                cmd=cmd[:at]+updated.encode()+b"\0"
                cmd+=bytes(-len(cmd)%8)
                cmd[4:8]=struct.pack("<I",len(cmd))
        new.append(cmd)
    rpath=b"@executable_path/Frameworks\0"
    new.append(struct.pack("<III",0x8000001c,12+len(rpath),12)+rpath)
    body=b"".join(new)
    require(len(body)<=old,"refusing to change section offsets")
    struct.pack_into("<II",b,16,len(new),len(body))
    b[32:32+old]=body.ljust(old,b"\0")
    return b
def load(b):
    return [b[x:x+l] for c,x,l in commands(b) if c in (0x32,12,0x8000001c,0x80000018,0x8000001F,0x80000023)]
def text_section(b):
    for c,x,l in commands(b):
        if c!=0x19:continue
        for i in range(struct.unpack_from("<I",b,x+64)[0]):
            off=x+72+i*80
            if b[off:off+16].rstrip(b"\0")==b"__text":
                length,pos=struct.unpack_from("<QI",b,off+40)
                return b[pos:pos+length]
    raise ValueError("no text")
def replay(artifact,dst,editor=False):
    dst.mkdir(parents=True,exist_ok=True)
    name="Orchid" if editor else "MacProbe"
    file=artifact/(name+"-resign.ipa")
    check(file,False)
    with zipfile.ZipFile(file) as z:
        final=z.read("Payload/"+name+".app/"+name)
        [(minimum,sdk)]=[struct.unpack_from("<II",final,o+12) for c,o,l in commands(final) if c==0x32]
        source=dst/"MacProbe-mac"
        if editor:
            with zipfile.ZipFile(artifact/"Orchid-mac.zip") as mac:
                source.write_bytes(mac.read("Orchid.app/Contents/MacOS/Orchid"))
        else:shutil.copyfile(artifact/"iphoneos-MacProbe-mac",source)
        p=dst/"MacProbe"
        subprocess.run([sys.executable,str(Path(__file__).with_name("retag.py")),source,p,"ios",
                        f"{sdk>>16}.{sdk>>8&255}.{sdk&255}",f"{minimum>>16}.{minimum>>8&255}"],check=True)
        local=rebuild(bytearray(p.read_bytes()))
        p.write_bytes(local)
        require(load(local)==load(final),"load command discrepancy")
        code=text_section(local)
        require(code and code==text_section(final)==text_section(source.read_bytes()),"code discrepancy")
        print("Matched LC_BUILD_VERSION, dylib loads (including weak imports) and LC_RPATH",len(load(local)),"commands. __text SHA256",hashlib.sha256(code).hexdigest())
        print("The local scratch executable is not re-signed. Repacking the original signed files.")
        ipa=dst/(name+"-repacked.ipa")
        with zipfile.ZipFile(ipa,"w") as z2:
            for entry in z.infolist():
                with z.open(entry) as original,z2.open(copy.copy(entry),"w") as packet:
                    shutil.copyfileobj(original,packet,length=1048576)
        with zipfile.ZipFile(ipa) as z2:
            def digest(archive,n):
                h=hashlib.sha256()
                with archive.open(n) as stream:
                    for part in iter(lambda:stream.read(1048576),b""):h.update(part)
                return h.digest()
            require(z.namelist()==z2.namelist() and all(digest(z,n)==digest(z2,n) for n in z.namelist()),"repack changed content")
            print("WINDOWS_REPACK_PASS all",len(z.namelist()),"archive members kept verbatim")
        check(ipa,False)
if __name__=="__main__":
    replay(Path(sys.argv[1]),Path(sys.argv[2]),"--editor" in sys.argv)

