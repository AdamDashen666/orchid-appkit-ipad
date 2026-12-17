"""Local-only Orchid integrity and post-signing comparison for Windows/macOS.
Does not print identity data, profile devices or certificate contents.
No network, no keychain access and no need for a private key.
"""
import argparse,hashlib,os,plistlib,re,shutil,stat,struct,subprocess,tempfile,zipfile
from pathlib import Path
from retag import commands
from check_ipa import require,inspect,profile_check,signature_slots
from windows_replay import text_section

def openssl():
    exe=shutil.which("openssl")
    if not exe and os.name=="nt":
        git=Path(os.environ.get("ProgramFiles",r"C:\Program Files"))/"Git/usr/bin/openssl.exe"
        if git.is_file():exe=str(git)
    require(exe,"OpenSSL is required for a personally signed IPA")
    return exe

def cms(data,detached=None):
    with tempfile.TemporaryDirectory() as td:
        signer=Path(td)/"signer.pem"
        argv=[openssl(),"cms","-verify","-noverify","-binary","-inform","DER","-signer",str(signer)]
        if detached is not None:
            content=Path(td)/"directory"
            content.write_bytes(detached)
            argv+=["-content",str(content)]
        result=subprocess.run(argv,input=data,capture_output=True,timeout=25)
        require(result.returncode==0 and signer.is_file(),"CMS cryptographic integrity verification failed")
        cert=subprocess.run([openssl(),"x509","-in",str(signer),"-outform","DER"],capture_output=True,timeout=15)
        require(cert.returncode==0 and cert.stdout,"cannot inspect signer certificate")
        valid=subprocess.run([openssl(),"x509","-in",str(signer),"-checkend","0","-noout"],capture_output=True,timeout=15)
        require(valid.returncode==0,"expired signer certificate")
        return result.stdout,cert.stdout

def signature(b):
    entries=[struct.unpack_from("<II",b,x+8) for c,x,l in commands(b) if c==0x1d]
    require(len(entries)==1,"missing or duplicate LC_CODE_SIGNATURE")
    return signature_slots(b,*entries[0])

def mapped_sections(b):
    """Compare every file-backed section. Re-signing may change the link-edit blob."""
    result={}
    for c,x,n in commands(b):
        if c!=0x19:continue
        count=struct.unpack_from("<I",b,x+64)[0]
        require(72+80*count<=n,"corrupt segment section count")
        for index in range(count):
            off=x+72+index*80
            name=b[off:off+32]
            addr,length,start=struct.unpack_from("<QQI",b,off+32)
            flags=struct.unpack_from("<I",b,off+64)[0]
            require(name not in result,"duplicate Mach-O section")
            empty=(flags&0xff) in (1,12,18)
            require(empty or start+length<=len(b),"Mach-O section outside file")
            result[name]=(addr,length,flags,None if empty else hashlib.sha256(memoryview(b)[start:start+length]).digest())
    require(result,"No mapped Mach-O sections")
    return result

def attributes(b,plist,ent,hashes,identity):
    dependencies=[]
    for c,x,l in commands(b):
        if c in (12,13,0x80000018,0x8000001c,0x8000001f,0x80000023):
            p=struct.unpack_from("<I",b,x+8)[0]
            require(12<=p<l and b"\0" in b[x+p:x+l],"invalid load path")
            dependencies.append((c,b[x+p:x+l].split(b"\0",1)[0]))
    return dict(text=hashlib.sha256(text_section(b)).digest(),sections=mapped_sections(b),loads=dependencies,resources=hashes,
                identity=identity,ent=ent,info=plist)

def validate_bundle(z,root,main,signed,expected=None,editor_export=False):
    info=z.read(root+"Info.plist")
    plist=plistlib.loads(info)
    name=plist["CFBundleExecutable"]
    require(name==expected,"wrong executable")
    b=z.read(root+name)
    kind="Orchard" if editor_export else name if name in ("Orchard","Pulse","OrcCC","OrchidNative","OrchidCheck","OrchidOne","OrchidTwo","OrchidBuild","OrchidForge","OrchidPlan") else "shim"
    if kind=="shim" and name in ("Orchid","AppKitShim") and plist.get("MinimumOSVersion")=="18.0":
        require(plist.get("CFBundleVersion","").isdigit() and int(plist["CFBundleVersion"])>=24,"unknown studio editor")
        kind="studio"
    ent,adhoc,has_cms=inspect(b,main,kind)
    require(struct.unpack_from("<I",b,12)[0]==(2 if main else 6),"unexpected Mach-O file type")
    require(plist.get("CFBundlePackageType")==("APPL" if main else "FMWK"),"unexpected package type")
    require(plist.get("CFBundleSupportedPlatforms")==["iPhoneOS"],"not a device bundle")
    if main:
        require(plist.get("UIDeviceFamily")==[2],"device family changed")
        require(plist.get("UIFileSharingEnabled") and plist.get("LSSupportsOpeningDocumentsInPlace"),"file sharing unavailable")
    slots=signature(b)
    if not main:
        require(not ent and root+"embedded.mobileprovision" not in z.namelist(),"framework carries app entitlements or a profile")
    if signed and main:
        print("Entitlement representations", "XML" if 5 in slots else "", "DER" if 7 in slots else "DER absent (review before use)")
    if editor_export and not signed:
        # LLD signs its pages only. The first full bundle signature is made later.
        require(adhoc and not has_cms and not ent,"expected a raw LLD export")
        require(z.namelist()==[root+"Info.plist",root+name],"expected a two-entry raw export")
        require(root=="Payload/"+name+".app/" and z.getinfo(root+name).external_attr>>16==0o100755,"wrong export layout")
        bid="org.localtest.orchidchild"+("" if name=="Orchard" else "."+name.lower())
        require(plist["CFBundleIdentifier"]==bid,"unexpected export identifier")
        print("Raw IPA from Orchid. Mach-O pages checked. Info.plist is not yet signed.")
        return attributes(b,plist,ent,{},None)
    cd=slots[0]
    h,identifier,special=struct.unpack_from(">III",cd,16)
    width,typ=struct.unpack_from(">BB",cd,36)
    algorithm={1:'sha1',2:'sha256',3:'sha256',4:'sha384'}[typ]
    require(width=={1:20,2:32,3:20,4:48}[typ] and special>=3 and h>=special*width,"unexpected code directory")
    require(cd[identifier:].split(b"\0",1)[0].decode()==plist['CFBundleIdentifier'],"CodeDirectory identifier differs from Info.plist")
    resources=z.read(root+"_CodeSignature/CodeResources")
    for key,data in [(1,info),(2,slots.get(2)),(3,resources),(5,slots.get(5)),(7,slots.get(7))]:
        if data is None and key<=special:
            require(not any(cd[h-key*width:h-(key-1)*width]),'slot missing for recorded digest '+str(key))
        if data is not None:
            pos=h-key*width
            require(key<=special and cd[pos:pos+width]==hashlib.new(algorithm,data).digest()[:width],
                    "CodeDirectory special slot mismatch "+str(key))
    recorded=plistlib.loads(resources).get("files2",{})
    hashes={}
    for rel,rec in recorded.items():
        if 'hash2' in rec:
            require(root+rel in z.namelist() and hashlib.sha256(z.read(root+rel)).digest()==rec['hash2'],"resource integrity mismatch "+rel)
    for k in z.namelist():
        if k.endswith("/") or not k.startswith(root):continue
        rel=k[len(root):]
        if main and rel.startswith("Frameworks/"):continue
        if rel in (name,"Info.plist","_CodeSignature/CodeResources"):continue
        if main and rel=="embedded.mobileprovision":continue
        require("hash2" in recorded.get(rel,{}),"resource not covered by SHA-256: "+rel)
        hashes[rel]=recorded[rel]['hash2'].hex()
    if signed and main and name=="Orchid" and kind=="studio":
        from resource_seals import verified_resources
        payload=verified_resources(hashes,lambda key:z.read(root+key))
        if len(hashes)!=len(payload):
            print("Validated optional data-bundle resource manifests",len(hashes)-len(payload))
        hashes=payload
    identity=None
    if signed:
        require(not adhoc and has_cms,"main and framework must be personally signed")
        _,identity=cms(slots[65536][8:],cd)
    else:
        require(adhoc and not has_cms,"expected the original ad-hoc lab package")
    print(name,"special slots and sealed resources OK",len(recorded))
    return attributes(b,plist,ent,hashes,identity)

def snapshot(path,signed=False,device=None,editor_export=False):
    with zipfile.ZipFile(path) as z:
        members=z.infolist()
        names=z.namelist()
        require(len(names)==len(set(n.casefold() for n in names)) and 0<len(names)<600,"unexpected or duplicate ZIP names")
        require(all(not n.startswith(('/','\\')) and '\\' not in n and '..' not in n.split('/') for n in names),"bad ZIP paths")
        require(all(not stat.S_ISLNK(m.external_attr>>16) for m in members),"symlinks not expected")
        require(sum(m.file_size for m in members)<440000000 and z.testzip() is None,"invalid or oversized archive")
        roots=[n[:-10] for n in names if n.startswith("Payload/") and n.count("/") == 2 and n.endswith(".app/Info.plist")]
        require(len(roots)==1,"expected one app")
        root=roots[0]
        require(all(n.startswith(root) or not n.startswith("Payload/") or n=="Payload/" for n in names),"unexpected second payload")
        info=plistlib.loads(z.read(root+"Info.plist"))
        exe=info.get("CFBundleExecutable")
        if editor_export:
            require(isinstance(exe,str) and re.fullmatch("[A-Za-z][A-Za-z0-9]{0,39}",exe),"invalid project product name")
            frameworks=[]
        else:
            require(exe in ("Orchid","OrchidNative","Orchard","Pulse","MacProbe","OrchidCheck","OrchidBuild","OrchidForge"),"unrecognized app")
            frameworks={"OrchidForge":["OrcCC"],"OrchidBuild":[],"OrchidCheck":["OrchidOne","OrchidTwo"],"Orchard":[],"Pulse":[],"Orchid":["AppKitShim"],"OrchidNative":["OrcCC"],"MacProbe":["AppKitShim"]}[exe]
        if exe=="MacProbe" and info.get("NSPrincipalClass")=="LocalStudioApplication": frameworks.append("StudioKit")
        if exe=="Orchid" and root+"Frameworks/OrcCC.framework/Info.plist" in names: frameworks.append("OrcCC")
        if exe=="Orchid" and int(info["CFBundleVersion"])>=24:
            require("OrcCC" in frameworks and info["MinimumOSVersion"]=="18.0","incomplete studio app")
            frameworks.append("OrchidPlan")
        expected={f+".framework" for f in frameworks}
        sub=root+"Frameworks/"
        require({n[len(sub):].split("/")[0] for n in names if n.startswith(sub) and not n.endswith("/")}==expected,"unexpected framework list")
        app=validate_bundle(z,root,True,signed,exe,editor_export)
        nested=[validate_bundle(z,sub+f+".framework/",False,signed,f) for f in frameworks]
        if signed:
            require(all(app["identity"]==f["identity"] for f in nested),"different framework and app signers")
            payload,unused=cms(z.read(root+"embedded.mobileprovision"))
            profile=plistlib.loads(payload)
            require(app["identity"] in profile["DeveloperCertificates"],"app certificate is not in profile")
            profile_check(profile,app["ent"],app["info"]["CFBundleIdentifier"])
            if device and profile.get('ProvisionsAllDevices') is not True:
                require(device.strip().casefold() in {x.casefold() for x in profile.get("ProvisionedDevices",[])},"device not in profile")
                print("Provided device identifier found in profile")
            print("CMS contents intact, same certificate in app, nested code and profile")
        else:require(root+"embedded.mobileprovision" not in names,"original should not contain a profile")
        return (app,*nested)

def compare(original,candidate):
    require(len(original)==len(candidate),"changed number of frameworks")
    for first,second in zip(original,candidate):
        label=first["info"]["CFBundleExecutable"]
        for field in ["text","sections","loads","resources"]:
            require(first[field]==second[field],label+" mismatch: "+field)
        for field in ["CFBundleExecutable","CFBundlePackageType","MinimumOSVersion","UIDeviceFamily","CFBundleShortVersionString","CFBundleVersion","CFBundleSupportedPlatforms","UIApplicationSceneManifest","NSPrincipalClass","UIFileSharingEnabled","LSSupportsOpeningDocumentsInPlace","UISupportedInterfaceOrientations","UISupportedInterfaceOrientations~ipad","UIRequiresFullScreen","UILaunchScreen","UIMainStoryboardFile","UIBackgroundModes","LSSupportsOpeningDocumentsInPlace~ipad","UIFileSharingEnabled~ipad"]:
            require(first["info"].get(field)==second["info"].get(field),label+" changed "+field)
        for key in first["ent"]:
            require(key in second['ent'] and plistlib.dumps(first['ent'][key])==plistlib.dumps(second['ent'][key]),label+" changed entitlement "+key)
        extras=set(second["ent"])-set(first["ent"])
        if extras:print(label,"new entitlement keys (review):",sorted(extras))
        require(not any(k.startswith(("com.apple.private.","com.apple.security.cs.")) or k in ("dynamic-codesigning","run-unsigned-code","platform-application") for k in extras),"unexpected restricted capability")
    print("Original code sections, dependency paths, local compiler resources and baseline entitlements matched.")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original",type=Path)
    parser.add_argument("resigned",type=Path,nargs="?")
    parser.add_argument("--check-device",action="store_true",help="prompt privately for local device-list matching")
    parser.add_argument("--from-editor",action="store_true",help="original is the two-entry IPA exported directly by Orchid")
    opts=parser.parse_args()
    before=snapshot(opts.original,editor_export=opts.from_editor)
    if opts.check_device:
        import getpass
        require(opts.resigned,"supply a signed package for device matching")
        device=getpass.getpass("Local iPad UDID (not printed): ").strip()
        require(device,"empty device identifier")
    else:device=None
    if opts.resigned:compare(before,snapshot(opts.resigned,True,device,opts.from_editor))
    print("Offline checks only. Apple trust, revocation, iPad registration, installation and runtime are unverified.")
