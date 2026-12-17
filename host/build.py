"""Observe the stock Mac IDE build of the local trusted fixture before running the CLI."""
from pathlib import Path
import subprocess,time,os,hashlib

def call(*args,timeout=8):
    try:
        return subprocess.run(list(map(str,args)),capture_output=True,text=True,errors="replace",timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args,124,"","time limit")

def process_names():
    known={"swift-frontend","swift-driver","swiftc","XCBBuildService","SWBBuildService","SourceKitService",
           "SourceKitServiceInProc","sourcekit-lsp","XCBuildService","ClangService","ld","clang","swift-build",
           "Xcode","SourceKitService.xpc","xcodebuild","com.apple.dt.Xcode.sourcecontrol.Git","clangd","lldb-rpc-server"}
    return {Path(line.strip()).name for line in call("ps","-axo","comm=").stdout.splitlines()} & known

def observe(tick=None):
    assert os.environ.get('GITHUB_ACTIONS')=='true'
    data=(Path.home()/'Library/Developer/Xcode/DerivedData').resolve()
    def products():
        return [p for p in data.glob('TrailStats-*/Build/Products/Debug/TrailStats')
                if p.is_file() and not p.is_symlink() and data in p.resolve().parents]
    report={"clean":not products(),"pressed":False,"before":sorted(process_names())}
    pids=call("pgrep","-x","Xcode").stdout.split()
    if len(pids)!=1 or not report["clean"]:return report
    for key in ("display","build"):
        result=call("work/menu",pids[0],key)
        report[key]=result.returncode
        print('IDE_MENU',key,result.returncode,flush=True)
        if result.returncode:return report
        if key=="display":time.sleep(.8)
    report["pressed"]=True
    start=time.monotonic()
    names=set()
    last=0
    while time.monotonic()-start<110:
        if tick:tick()
        names.update(process_names())
        files=products()
        if len(files)==1:
            path=files[0]
            size=path.stat().st_size
            if size==last and size>4096 and os.access(path,os.X_OK):
                time.sleep(1.2)
                report["bytes"]=path.stat().st_size
                report["sha256"]=hashlib.sha256(path.read_bytes()).hexdigest()
                report["archs"]=call("xcrun","lipo","-archs",path).stdout.split()
                if report["archs"]==["arm64"]:
                    r=call(path)
                    report["executed"]={"status":r.returncode,"info":r.stdout.strip()[:100]}
                break
            last=size
        time.sleep(.25)
    report["during"]=sorted(names)
    report["wait"]=round(time.monotonic()-start,2)
    return report
