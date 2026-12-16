"""Offline inspection of MacProbe before/after NB signing. Never uploads credentials."""
import argparse,datetime,fnmatch,hashlib,plistlib,struct,subprocess,zipfile
from retag import commands,version
def require(test,msg):
    if not test: raise ValueError(msg)
def parse_signature(buf,off,length):
    magic,size,n=struct.unpack_from(">III",buf,off)
    require(magic==0xfade0cc0 and size<=length and off+length<=len(buf),"invalid signature")
    slots={}
    for i in range(n):
        tag,rel=struct.unpack_from(">II",buf,off+12+8*i)
        sigmagic,count=struct.unpack_from(">II",buf,off+rel)
        require(rel+count<=size,"bad signature offset")
        slots[tag]=buf[off+rel:off+rel+count]
    cd=slots[0]
    magic,_,_,flags,h,_,_,pages,limit,width,typ,_,bits=struct.unpack_from(">9I4B",cd)
    require(magic==0xfade0c02 and limit==off and 0<bits<=20,"unsupported CodeDirectory")
    step=1<<bits
    require(pages==(limit+step-1)//step,"invalid page count")
    algo={1:"sha1",2:"sha256",3:"sha256",4:"sha384"}[typ]
    for i in range(pages):
        digest=hashlib.new(algo,buf[i*step:min((i+1)*step,limit)]).digest()[:width]
        require(digest==cd[h+i*width:h+(i+1)*width],"code hash mismatch")
    ent=plistlib.loads(slots[5][8:]) if 5 in slots else {}
    return ent, bool(flags&2),len(slots.get(0x10000,b""))>8,pages
def inspect(buf,main,component="shim"):
    paths=[]; rpaths=[];platform=None;sig=None
    for c,x,l in commands(buf):
        if c==0x32:platform,minimum,sdk=struct.unpack_from("<III",buf,x+8)
        if c==0x1d:sig=parse_signature(buf,*struct.unpack_from("<II",buf,x+8))
        if c in (12,0x80000018,0x8000001c,0x8000001f,0x80000023,13):
            pos=struct.unpack_from("<I",buf,x+8)[0]
            path=buf[x+pos:x+l].split(b"\0")[0].decode()
            (rpaths if c==0x8000001c else paths).append(path)
    require(platform==2 and minimum==version("16.0" if component=="OrcCC" else "17.0"),"unexpected platform or minimum OS")
    if component=="shim":
        require("@rpath/AppKitShim.framework/AppKitShim" in paths,"shim name mismatch")
    elif component in ("OrchidNative","OrcCC"):
        require("@rpath/OrcCC.framework/OrcCC" in paths,"native engine name mismatch")
    elif component in ("Orchard","Pulse"):
        require("/System/Library/Frameworks/UIKit.framework/UIKit" in paths,"missing UIKit")
        require(not any(p.startswith("@") for p in paths),"unexpected child dependency")
    else: raise ValueError("unknown component")
    require(not any("/Versions/" in s or "/AppKit.framework/" in s for s in paths),"macOS dependency")
    if main and component not in ("Orchard","Pulse"):require("@executable_path/Frameworks" in rpaths,"no Frameworks rpath")
    require(sig,"no code signature")
    ent,adhoc,cms,pages=sig
    print("main" if main else "framework",f"arm64 iOS {minimum>>16}+, hashed pages",pages,"adhoc",adhoc,"CMS present",cms,"entitlement keys",sorted(ent))
    return ent,adhoc,cms
def profile_check(profile,ent,bid):
    p=profile["Entitlements"]
    aid=ent.get("application-identifier","")
    team=ent.get("com.apple.developer.team-identifier")
    require(team and team in profile.get("TeamIdentifier",[]),"team mismatch")
    require(aid in [x+"."+bid for x in profile["ApplicationIdentifierPrefix"]],"bundle id mismatch")
    require(fnmatch.fnmatchcase(aid,p["application-identifier"]),"App ID not authorized")
    now=datetime.datetime.now(datetime.timezone.utc)
    expiry=profile["ExpirationDate"]
    if expiry.tzinfo is None:expiry=expiry.replace(tzinfo=datetime.timezone.utc)
    require(expiry>now,"expired profile")
    require(profile.get("ProvisionedDevices"),"no devices in profile")
    for k,v in ent.items():
        require(k in p,"entitlement absent in profile: "+k)
        if isinstance(v,bool): require(not v or p[k] is True,"unauthorized "+k)
        elif isinstance(v,str): require(fnmatch.fnmatchcase(v,p[k]),"unauthorized "+k)
        elif isinstance(v,list): require(all(any(fnmatch.fnmatchcase(s,x) for x in p[k]) for s in v),"unauthorized "+k)
        else: require(v==p[k],"manual review needed: "+k)
    print("profile fields consistent; individual device eligibility and certificate trust unverified")
def check(file,signed):
    with zipfile.ZipFile(file) as z:
        names=z.namelist()
        require(len(set(names))==len(names) and not any("\\" in n or ".." in n.split("/") for n in names),"invalid ZIP paths")
        require(sum(i.file_size for i in z.infolist())<440000000 and z.testzip() is None,"oversized or corrupt probe")
        root,=[n[:-10] for n in names if n.startswith("Payload/") and n.count("/")==2 and n.endswith(".app/Info.plist")]
        info=plistlib.loads(z.read(root+"Info.plist"))
        require(info["CFBundleExecutable"] in ("MacProbe","Orchid") and 2 in info["UIDeviceFamily"],"unexpected app")
        print("Bundle ID",info["CFBundleIdentifier"])
        fw=root+"Frameworks/AppKitShim.framework/"
        require(plistlib.loads(z.read(fw+"Info.plist"))["CFBundleExecutable"]=="AppKitShim","framework metadata")
        e,a,c=inspect(z.read(root+info["CFBundleExecutable"]),True)
        _,fa,fc=inspect(z.read(fw+"AppKitShim"),False)
        cc=root+"Frameworks/OrcCC.framework/"
        if cc+"Info.plist" in names:
            require(plistlib.loads(z.read(cc+"Info.plist"))["CFBundleExecutable"]=="OrcCC","OrcCC metadata mismatch")
            _,ca,ck=inspect(z.read(cc+"OrcCC"),False,"OrcCC")
            if signed:require(ck and not ca,"sign the native compiler framework too")
        if info.get("NSPrincipalClass")=="LocalStudioApplication":
            kit=root+"Frameworks/StudioKit.framework/"
            require(plistlib.loads(z.read(kit+"Info.plist"))["CFBundleExecutable"]=="StudioKit","StudioKit metadata mismatch")
            _,ka,kc=inspect(z.read(kit+"StudioKit"),False)
            if signed: require(kc and not ka,"StudioKit must be signed")
        if signed:
            require(c and fc and not a and not fa,"main and nested framework must both be signed")
            raw=z.read(root+"embedded.mobileprovision")
            from compare_signing import openssl
            result=subprocess.run([openssl(),"cms","-verify","-inform","DER","-noverify","-binary"],input=raw,capture_output=True,timeout=30)
            require(result.returncode==0,"profile CMS integrity failed")
            profile_check(plistlib.loads(result.stdout),e,info["CFBundleIdentifier"])
        else:
            print("embedded profile",root+"embedded.mobileprovision" in names)
        print("Structural checks passed. Does not verify signer trust, installation or launch.")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("ipa")
    p.add_argument("--signed",action="store_true")
    args=p.parse_args()
    check(args.ipa,args.signed)
