"""Check Orchid IPA, confirm the macOS and iPad text sections, audit the UI test evidence."""
from pathlib import Path
import hashlib,sys,struct,zipfile,re,plistlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from check_ipa import check,require
from retag import commands
from windows_replay import text_section
from runtime_log import check_runtime

def read(b):
    platform=None
    deps=[]
    for c,x,l in commands(b):
        if c==0x32: platform=struct.unpack_from("<I",b,x+8)[0]
        if c in (12,0x80000018,0x8000001F):
            offset=struct.unpack_from("<I",b,x+8)[0]
            deps.append((c,b[x+offset:x+l].split(b"\0")[0].decode()))
    return platform,deps
def verify(folder,ui=True):
    ipa=folder/"Orchid-resign.ipa"
    check(ipa,False)
    with zipfile.ZipFile(folder/"Orchid-mac.zip") as z:
        require(z.testzip() is None,"bad mac archive")
        before=z.read("Orchid.app/Contents/MacOS/Orchid")
    with zipfile.ZipFile(ipa) as z:
        after=z.read("Payload/Orchid.app/Orchid")
        build=int(plistlib.loads(z.read("Payload/Orchid.app/Info.plist"))["CFBundleVersion"])
        if build>=24:
            from studio_records import verify_pair
            verify_pair(folder)
        import json, gzip
        root="Payload/Orchid.app/Compiler/"
        lock=json.loads(z.read(root+"toolchain.lock.json"))
        sys.path.insert(0,str(Path(__file__).resolve().parent/"compiler"))
        from assets import assets,extra,sdk
        require(sorted(e["gz"] for e in lock["assets"])==sorted([k for k in assets if k!=sdk]+[extra]),"toolchain list mismatch")
        for entry in lock["assets"]:
            data=z.read(root+entry["gz"])
            trusted=assets[entry["gz"]][1] if entry["gz"]!=extra else "281c68555fb4290bef55c0489e7733825c5e0758f65d82b83a846d17e2e47954"
            require(entry["sha256"]==trusted,"wrong toolchain version")
            require(hashlib.sha256(data).hexdigest()==entry["gzSha256"],"toolchain resource mismatch")
            require(hashlib.sha256(gzip.decompress(data)).hexdigest()==entry["sha256"],"toolchain gzip mismatch")
        require(b"connect-src 'none'" in z.read(root+"boot.html"),"offline page policy")
        print("Offline compiler, WASI SDK and linker verified")
        require(len(z.read("Payload/Orchid.app/SwiftSyntax-LICENSE.txt"))>10000,"missing Swift license")
    a,old=read(before)
    b,new=read(after)
    require((a,b)==(1,2),"expected macOS -> iOS")
    expected=[]
    for c,path in old:
        path=re.sub(r"\.framework/Versions/[^/]+/",".framework/",path)
        if path.endswith("AppKit.framework/AppKit"):
            path="@rpath/AppKitShim.framework/AppKitShim"
        expected.append((c,path))
    require(new==expected,"unexpected dependency changes")
    code=text_section(before)
    require(code and code==text_section(after),"__text mismatch")
    print("macOS → iOS __text unchanged",len(code),"bytes",hashlib.sha256(code).hexdigest())
    print("checked",len(new),"dylib loads including weak imports")
    print("IPA SHA256",hashlib.sha256(ipa.read_bytes()).hexdigest())
    if not ui:return
    if build>=26:
        require('ORCHID_CLOSE_SHEET_PASS' in (folder/'ui.log').read_text(encoding='utf8'),'missing sheet check')
    if build>=25:
        from verify_components import replay
        replay(folder)
    if build>=24:
        from studio_records import check as validate_studio
        require(validate_studio(folder)==(6,10),'incomplete Swift Build audit')
    require("DESKTOP_APPKIT_PASS" in (folder/"desktop-run.log").read_text(encoding="utf-8"),"Mac AppKit test incomplete")
    log=(folder/"ui.log").read_text(encoding="utf-8")
    start=(folder/"start.stderr").read_text(encoding="utf-8")
    events=(folder/"events.log").read_text(encoding="utf-8")
    require("SPLIT_CONFLICT_PASS" in log and "ORCHID_UI_PASS" in log and "** TEST SUCCEEDED **" in log,"incomplete user interface test")
    if build>=13:
        require("PAGE_WORKER_PASS" in (folder/"page-tests.log").read_text(encoding="utf-8"),"missing worker lifecycle unit test")
        require("worker recycle" in (folder/"events.log").read_text(encoding="utf-8"),"worker never recycled")
    for prefix in ["WASM", "TYPE_ERROR","STOP","RESTART","SOURCEKIT","FOUNDATION","TESTING","NAVIGATION","DIRTY_GUARD","DIAGNOSTIC"]:
        require("ORCHID_"+prefix+"_PASS" in log,"missing WebKit test "+prefix)
    native=(folder/"native-output.txt").read_text(encoding="utf-8").strip()
    require(native=="Total: 42 km" and ("CONSOLE "+native) in log and "ORCHID_PROJECT_PASS" in log,"project output mismatch")
    require(all(k in (folder/"build.log").read_text(encoding="utf-8") for k in ("PROJECT_METADATA_PASS","NATIVE_PROJECT_PASS")),"project controls missing")
    print("Xcode and WASI project output matched",native)
    wasm=(folder/"TrailStats-01.wasm").read_bytes()
    digest=hashlib.sha256(wasm).hexdigest()
    require(wasm[:8]==b"\0asm\1\0\0\0" and len(wasm)>10000,"invalid export")
    require("ORCHID_EXPORT_PASS" in log and all(f"TrailStats-{n:02d}.wasm" in log for n in [1,2]),"export UI failure")
    require("EXPORT_PAIR_MATCH "+str(len(wasm))+" "+digest in (folder/"simulator.log").read_text(encoding="utf-8"),"repeated build mismatch")
    require(digest+" "+native in (folder/"export-replay.log").read_text(encoding="utf-8"),"replay mismatch")
    print("Export SHA256",digest)
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"native"))
    from check_export import check_export
    require("ORCHID_NATIVE_PASS" in log and "INTEGRATED_CHILD_PASS" in (folder/"native-tests.log").read_text(encoding="utf-8"),"native UI or child failed")
    require("ORCHID_APP_PROJECT_PASS" in log,"iPad project not selected")
    with zipfile.ZipFile(ipa) as z,zipfile.ZipFile(folder/"Orchard-project.zip") as sample:
        for rel in ("Score.swift","Window.m","Excluded.swift","Orchard.xcodeproj/project.pbxproj"):
            require(z.read("Payload/Orchid.app/Native/Examples/"+rel)==sample.read("Orchard/"+rel),"different inputs for "+rel)
        modules=json.loads((Path(__file__).resolve().parents[1]/"native/stdlib-lock.json").read_text())
        for name,expected in modules.items():
            if name.startswith(("shims/","iphoneos/")) and (build>=11 or not name.endswith(".tbd")):
                require(hashlib.sha256(z.read("Payload/Orchid.app/Native/Modules/"+name)).hexdigest()==expected["sha256"],"Swift native module mismatch")
    interactive=(folder/"child-ui.log").read_text(encoding="utf-8")
    require("** TEST EXECUTE SUCCEEDED **" in interactive or "** TEST SUCCEEDED **" in interactive,"child UI suite did not complete")
    require("Executed 1 test, with 0 failures" in interactive and "testGeneratedApplicationAndControl]' passed" in interactive,"missing passing child test case")
    for ident in ("orchardreference","orchidchild"):
        require("ORCHARD_INTERACTION_PASS org.localtest."+ident+" 42 49 42 35 42" in interactive,"button sequence differs")
    print("Xcode and Orchid simulator apps accepted all four taps with matching results")
    require("ORCHID_CHILD_READY score=42" in (folder/"child.log").read_text(encoding="utf-8"),"child UI result mismatch")
    d1=check_export(folder/"Orchard-01.ipa")
    if build>=20:
        require("IMPORT_COPY_PASS" in (folder/"collection.log").read_text(encoding="utf-8"),"no isolated import tests")
        require("ORCHID_IMPORT_DIRTY_PASS" in log and "ORCHID_IMPORT_CANCEL_PASS" in log,"missing open panel checks")
        require(all((folder/(name+".png")).stat().st_size>10000 for name in ("Pick-One","Pick-Folder")),"missing picker images")
    if build>=18:
        require("SIDEBAR_APPKIT_PASS" in (folder/"desktop-run.log").read_text(encoding="utf-8"),"Mac outline control")
        require("FILE_INDEX_PASS" in (folder/"build.log").read_text(encoding="utf-8"),"file index control")
        require("ORCHID_FILE_TREE_PASS" in log and "ORCHID_TREE_DIRTY_PASS" in log,"missing outline UI checks")
        require(all((folder/(name+".png")).stat().st_size>10000 for name in ("File-Tree","File-Filter")),"missing outline images")
    if build>=16:
        evidence=(folder/"collection.log").read_text(encoding="utf-8")
        require("ORCHID_WORKSPACE_READER_PASS" in evidence and "XCODE_WORKSPACE_PASS" in evidence,"incomplete workspace control")
        require("ORCHID_WORKSPACE_PASS TrailStats 42 Orchard-04" in log,"member selection missing")
        require(d1==check_export(folder/"Orchard-04.ipa"),"workspace changed native code")
        require(check_export(folder/"Orchard.sim.zip",True)==check_export(folder/"Orchard-04.sim.zip",True),"workspace changed simulator code")
        with zipfile.ZipFile(ipa) as z,zipfile.ZipFile(folder/"Expedition-workspace.zip") as sample:
            files={n for n in sample.namelist() if not n.endswith("/")}
            appRoot="Payload/Orchid.app/"
            embedded={n[len(appRoot):] for n in z.namelist() if n.startswith(appRoot+"Expedition/") and not n.endswith("/")}
            require(files==embedded and "Expedition/Expedition.xcworkspace/contents.xcworkspacedata" in files,"workspace contents")
            for f in files:require(z.read(appRoot+f)==sample.read(f),"workspace mismatch "+f)
        print("WORKSPACE_VERIFIED both schemes and both Orchard code sections match")
    require(d1==check_export(folder/"Orchard-02.ipa"),"native repeated code mismatch")
    check_export(folder/"Orchard.sim.zip",True)
    with zipfile.ZipFile(folder/"Orchard-resign.ipa") as sample:
        require(hashlib.sha256(text_section(sample.read("Payload/Orchard.app/Orchard"))).hexdigest()==d1,"device child re-sign changed code")
    if build>=10:
        require("ORCHID_RECOVERY_PASS" in log and "Score.swift:1:" in log and "cannot convert" in log,"missing compile failure or recovery")
        updated=(folder/"Updated.swift").read_text(encoding="utf-8")
        require(updated=='@_silgen_name("orchid_score")\npublic func score(_ a:Int32,_ b:Int32)->Int32 { a &* b &+ 3 }',"editor did not save the changed function")
        changed=check_export(folder/"Orchard-03.ipa")
        require(changed!=d1,"device file is stale after changes")
        require(check_export(folder/"Orchard-03.sim.zip",True)!=check_export(folder/"Orchard.sim.zip",True),"simulator file stale")
        with zipfile.ZipFile(folder/"Updated-resign.ipa") as sample:
            require(hashlib.sha256(text_section(sample.read("Payload/Orchard.app/Orchard"))).hexdigest()==changed,"edited copy mismatch")
        run=(folder/"rebuilt-ui.log").read_text(encoding="utf-8")
        require("ORCHARD_EDIT_PASS 45 52 45" in run and "Executed 1 test, with 0 failures" in run and ("** TEST EXECUTE SUCCEEDED **" in run or "** TEST SUCCEEDED **" in run),"changed application not confirmed")
        print("NATIVE_REBUILD_PASS changed output after deliberately invalid Swift, correction and rebuild")
    if build>=11:
        require("ORCHID_NATIVE_DIAGNOSTIC_PASS" in log and "ORCHID_PULSE_PASS" in log and "NATIVE_MULTI_PASS" in (folder/"build.log").read_text(encoding="utf-8"),"mixed source project did not pass")
        with zipfile.ZipFile(ipa) as z, zipfile.ZipFile(folder/"Pulse-project.zip") as sample:
            for rel in ("Water.swift","Support/Canvas.swift","Support/Controls.m","Support/Progress.c","Excluded.swift","Pulse.xcodeproj/project.pbxproj"):
                if build>=12 and not rel.endswith("pbxproj"):rel="Sources/"+rel
                require(z.read("Payload/Orchid.app/Native/Pulse/"+rel)==sample.read("Pulse/"+rel),"different Pulse source "+rel)
            if build>=12:
                manifest=sample.read("Pulse/Pulse.xcodeproj/project.pbxproj")
                require(b"PBXFileSystemSynchronizedRootGroup" in manifest and b"membershipExceptions" in manifest and b"Water.swift in Sources" not in manifest,"missing synchronized folders")
                require("SYNC_TARGET_PASS" in (folder/"build.log").read_text(encoding="utf-8") and "ORCHID_SYNC_PASS" in log,"folder membership tests missing")
        for ident in ("pulsereference","orchidchild.pulse"):
            require("PULSE_INTERACTION_PASS org.localtest."+ident+" 750 1000 0 0 250" in interactive,"Pulse taps differ")
        require("PULSE_LAUNCH_PASS" in (folder/"pulse-tests.log").read_text(encoding="utf-8"),"missing Pulse launch")
        pd=check_export(folder/"Pulse-01.ipa",False,"Pulse")
        check_export(folder/"Pulse-01.sim.zip",True,"Pulse")
        with zipfile.ZipFile(folder/"Pulse-resign.ipa") as sample:
            require(hashlib.sha256(text_section(sample.read("Payload/Pulse.app/Pulse"))).hexdigest()==pd,"Pulse signing mismatch")
        print("NATIVE_SWIFT_UI_PASS Swift strings, C calculations and UIKit matched the Xcode reference")
    require("ORCHID READY" in start and "SHIM MISSING" not in start+events,"bad startup")
    check_runtime(start)
    for name,data in [("Draft-01.swift",b"let value = 42\nprint(value)"),("Draft-02.swift",b"let value ="),("Draft-03.swift",b"let left = 1"),("Draft-04.swift",b"let right = 2")]:
        require((folder/name).read_bytes()==data,"file content mismatch")
    print("UI and disk evidence OK")
if __name__=="__main__":
    verify(Path(sys.argv[1]),"--binaries-only" not in sys.argv)
