"""Offline inspection of MacProbe before/after NB signing. Never uploads credentials."""
import argparse,datetime,hashlib,plistlib,struct,subprocess,zipfile
from entitlements import read_slots
from retag import commands,version
def require(test,msg):
    if not test: raise ValueError(msg)
def signature_slots(buf,off,length):
    require(0<=off<=len(buf) and 12<=length<=len(buf)-off,"invalid signature range")
    magic,size,n=struct.unpack_from(">III",buf,off)
    require(magic==0xfade0cc0 and 1<=n<=64 and 12+8*n<=size<=length,"invalid signature")
    slots={}
    ranges=[]
    for i in range(n):
        tag,rel=struct.unpack_from(">II",buf,off+12+8*i)
        require(tag not in slots and 12+8*n<=rel<=size-8,"bad or duplicate signature offset")
        sigmagic,count=struct.unpack_from(">II",buf,off+rel)
        require(count>=8 and rel+count<=size,"invalid signature blob")
        require(all(rel>=end or rel+count<=start for start,end in ranges),"overlapping signature slots")
        ranges.append((rel,rel+count))
        slots[tag]=bytes(buf[off+rel:off+rel+count])
    require(len(slots.get(0,b""))>=44,"missing or short CodeDirectory")
    if 0x10000 in slots:require(slots[0x10000][:4]==bytes.fromhex("fade0b01"),"unexpected CMS header")
    return slots
def parse_signature(buf,off,length):
    slots=signature_slots(buf,off,length)
    cd=slots[0]
    magic,_,_,flags,h,_,special,pages,limit,width,typ,_,bits=struct.unpack_from(">9I4B",cd)
    require(magic==0xfade0c02 and limit==off and 0<bits<=20,"unsupported CodeDirectory")
    require(typ in (1,2,3,4) and width=={1:20,2:32,3:20,4:48}[typ],"invalid digest size")
    require(44+special*width<=h and h+pages*width<=len(cd),"invalid hash range")
    step=1<<bits
    require(pages==(limit+step-1)//step,"invalid page count")
    algo={1:"sha1",2:"sha256",3:"sha256",4:"sha384"}[typ]
    for i in range(pages):
        digest=hashlib.new(algo,buf[i*step:min((i+1)*step,limit)]).digest()[:width]
        require(digest==cd[h+i*width:h+(i+1)*width],"code hash mismatch")
    ent=read_slots(slots)
    return ent, bool(flags&2),len(slots.get(0x10000,b""))>8,pages
def inspect(buf,main,component="shim"):
    paths=[]; rpaths=[];ids=[];platform=None;sig=None
    for c,x,l in commands(buf):
        if c==0x32:
            require(platform is None and l>=24,"invalid or duplicate platform command")
            platform,minimum,sdk=struct.unpack_from("<III",buf,x+8)
        if c==0x1d:
            require(sig is None and l==16,"invalid or duplicate signature command")
            sig=parse_signature(buf,*struct.unpack_from("<II",buf,x+8))
        if c in (12,0x80000018,0x8000001c,0x8000001f,0x80000023,13):
            pos=struct.unpack_from("<I",buf,x+8)[0]
            path=buf[x+pos:x+l].split(b"\0")[0].decode()
            (rpaths if c==0x8000001c else paths).append(path)
            if c==13:ids.append(path)
    require(platform==2 and minimum==version({"OrcCC":"16.0","OrchidBuild":"18.0","OrchidForge":"18.0","OrchidPlan":"18.0","studio":"18.0"}.get(component,"17.0")),"unexpected platform or minimum OS")
    if component in ("shim","studio"):
        require("@rpath/AppKitShim.framework/AppKitShim" in paths,"shim name mismatch")
    elif component in ("OrchidNative","OrcCC"):
        require("@rpath/OrcCC.framework/OrcCC" in paths,"native engine name mismatch")
    elif component=="OrchidPlan":
        require(not main and ids==["@rpath/OrchidPlan.framework/OrchidPlan"],"build service ID mismatch")
        require(all(p in ids or p.startswith(("/System/Library/Frameworks/","/usr/lib/")) for p in paths),"unexpected service dependency")
        require(all(p.startswith(("@loader_path","@executable_path","/usr/lib/","/System/Library/")) and
                    ".." not in p.split("/") for p in rpaths),"unexpected build service search path")
    elif component in ("OrchidBuild","OrchidForge"):
        require(main and not ids,"standalone Swift Build executable expected")
        require("/System/Library/Frameworks/UIKit.framework/UIKit" in paths,"missing UIKit")
        require(all(p.startswith(("/System/Library/Frameworks/","/usr/lib/")) for p in paths),"unexpected app dependency")
        require(not any("/Users/" in s or "/Applications/" in s for s in rpaths),"host resource search path")
    elif component=="OrchidCheck":
        require(main and not ids,"diagnostic executable expected")
        for name in ("UIKit","Foundation"):
            require("/System/Library/Frameworks/"+name+".framework/"+name in paths,"missing "+name)
        require(not any(p.startswith("@") for p in paths),"the test frameworks must be loaded on demand")
    elif component in ("OrchidOne","OrchidTwo"):
        expected="@rpath/"+component+".framework/"+component
        require(not main and ids==[expected],"unexpected test framework install name")
        require([p for p in paths if p.startswith("@")]==ids,"unexpected test framework link")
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
def permitted_string(value,pattern):
    if not isinstance(value,str) or not isinstance(pattern,str):return False
    if any(x in value for x in ('*','?','[',']')):return False
    return value==pattern or (pattern.endswith('*') and pattern.count('*')==1 and value.startswith(pattern[:-1]))
def profile_check(profile,ent,bid):
    p=profile["Entitlements"]
    aid=ent.get("application-identifier","")
    team=ent.get("com.apple.developer.team-identifier")
    teams=profile.get("TeamIdentifier")
    prefixes=profile.get("ApplicationIdentifierPrefix")
    require(isinstance(teams,list) and isinstance(team,str) and team and team in teams,"team mismatch")
    require(isinstance(prefixes,list) and isinstance(bid,str) and bid and all(isinstance(x,str) and x for x in prefixes)
            and aid in [x+"."+bid for x in prefixes],"bundle id mismatch")
    require(permitted_string(aid,p["application-identifier"]),"App ID not authorized")
    if "Platform" in profile:require(isinstance(profile["Platform"],list) and "iOS" in profile["Platform"],"profile missing iOS")
    now=datetime.datetime.now(datetime.timezone.utc)
    expiry=profile["ExpirationDate"]
    if expiry.tzinfo is None:expiry=expiry.replace(tzinfo=datetime.timezone.utc)
    require(expiry>now,"expired profile")
    devices=profile.get("ProvisionedDevices")
    any_device=profile.get("ProvisionsAllDevices") is True
    require(not ("ProvisionedDevices" in profile and any_device),"conflicting profile device rules")
    require(any_device or (isinstance(devices,list) and devices and all(isinstance(x,str) and x for x in devices)),"no devices in profile")
    if any_device:print("Profile specifies ProvisionsAllDevices. No device list was validated.")
    print("DER-Encoded-Profile present:",bool(profile.get("DER-Encoded-Profile")),"(inner DER profile and Apple trust not validated)")
    for k,v in ent.items():
        require(k in p,"entitlement absent in profile: "+k)
        if isinstance(v,bool): require(type(p[k]) is bool and (not v or p[k] is True),"unauthorized "+k)
        elif isinstance(v,str): require(permitted_string(v,p[k]),"unauthorized "+k)
        elif isinstance(v,list): require(isinstance(p[k],list) and all(any(permitted_string(s,x) for x in p[k]) for s in v),"unauthorized "+k)
        else: require(type(v)==type(p[k]) and plistlib.dumps(v)==plistlib.dumps(p[k]),"manual review needed: "+k)
    print("profile fields consistent; individual device eligibility and certificate trust unverified")
def check(file,signed):
    with zipfile.ZipFile(file) as z:
        names=z.namelist()
        require(len(set(names))==len(names) and not any("\\" in n or ".." in n.split("/") for n in names),"invalid ZIP paths")
        require(sum(i.file_size for i in z.infolist())<440000000 and z.testzip() is None,"oversized or corrupt probe")
        root,=[n[:-10] for n in names if n.startswith("Payload/") and n.count("/")==2 and n.endswith(".app/Info.plist")]
        info=plistlib.loads(z.read(root+"Info.plist"))
        if info["CFBundleExecutable"] in ("OrchidBuild","OrchidForge"):
            from compare_signing import snapshot
            items=snapshot(file,signed)
            app=items[0]
            if info["CFBundleExecutable"]=="OrchidForge":
                require(len(items)==2 and items[1]["info"]["CFBundleExecutable"]=="OrcCC" and
                        not items[1]["ent"],"missing or mis-signed compiler")
                require("Native/Examples/Orchard.xcodeproj/project.pbxproj" in app["resources"],"missing sample")
            else:require(len(items)==1,"unexpected executable")
            require(info["MinimumOSVersion"]=="18.0","wrong Swift Build minimum OS")
            require(sum(k.endswith(".xcspec") for k in app["resources"])>=100,"spec resources missing")
            require("Notices.txt" in app["resources"],"no dependencies notice")
            print("Checked the Swift Build app bundle. Apple trust and execution unverified.")
            return
        if info["CFBundleExecutable"]=="OrchidCheck":
            from compare_signing import snapshot
            app,one,two=snapshot(file,signed)
            require(not one["ent"] and not two["ent"],"unexpected nested entitlements")
            print("Checked diagnostic and both local test frameworks. Signer trust and execution untested.")
            return
        require(info["CFBundleExecutable"] in ("MacProbe","Orchid") and 2 in info["UIDeviceFamily"],"unexpected app")
        print("Bundle ID",info["CFBundleIdentifier"])
        fw=root+"Frameworks/AppKitShim.framework/"
        shim=plistlib.loads(z.read(fw+"Info.plist"))
        require(shim["CFBundleExecutable"]=="AppKitShim","framework metadata")
        studio=info["CFBundleExecutable"]=="Orchid" and int(info["CFBundleVersion"])>=24
        if studio:require(shim['MinimumOSVersion']==info['MinimumOSVersion']=='18.0','mixed deployment targets')
        component="studio" if studio else "shim"
        e,a,c=inspect(z.read(root+info["CFBundleExecutable"]),True,component)
        _,fa,fc=inspect(z.read(fw+"AppKitShim"),False,component)
        cc=root+"Frameworks/OrcCC.framework/"
        if cc+"Info.plist" in names:
            require(plistlib.loads(z.read(cc+"Info.plist"))["CFBundleExecutable"]=="OrcCC","OrcCC metadata mismatch")
            _,ca,ck=inspect(z.read(cc+"OrcCC"),False,"OrcCC")
            if signed:require(ck and not ca,"sign the native compiler framework too")
        planner=root+"Frameworks/OrchidPlan.framework/"
        require((planner+"Info.plist" in names)==studio,"unexpected build service inventory")
        if studio:
            require(cc+"Info.plist" in names and info["MinimumOSVersion"]=="18.0","missing native compiler or wrong minimum")
            service=plistlib.loads(z.read(planner+"Info.plist"))
            require(service["CFBundleExecutable"]=="OrchidPlan" and service["CFBundleSupportedPlatforms"]==["iPhoneOS"] and
                    service["MinimumOSVersion"]=="18.0","invalid build service metadata")
            require(len([s for s in names if s.endswith(".xcspec")])==132 and root+"SwiftBuild-Notices.txt" in names,"incomplete Swift Build resources")
            pe,pa,pc=inspect(z.read(planner+"OrchidPlan"),False,"OrchidPlan")
            require(not pe,"unexpected build service entitlements")
            if signed:require(pc and not pa,"sign the build service framework too")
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
