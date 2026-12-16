"""Offline checks for an unmodified Xcode on macOS. Keep UI and shell evidence separate."""
from pathlib import Path
import argparse,json,hashlib

def require(value,why):
    if not value:raise ValueError(why)

def visible(app):
    return (app.get("ax") and app.get("active") and app.get("started") and not app.get("hidden")
            and any(w["layer"]==0 and w["displayed"] and w["sized"] and w["sampleTitle"] for w in app["windowList"]))

def markers(app):
    if not visible(app):return set()
    if not all(app['mapped'].get(k) for k in ('AppKit','IDEKit','IDEFoundation','DVTKit','SourceEditor','IDESourceEditor')):
        return set()
    found=set()
    for w in app["panel"]["windows"]:
        labels=set(w["labels"])
        if w["roles"].get("AXTextArea")!=1:continue
        for name in ("main","distance"):
            for line in (1,2):
                if 'sample-'+name+'-swift' in labels and f'sample-cursor-line-{line}' in labels:
                    found.add((name,line))
    return found

def verify(d,gui=False):
    require(d['control']["control"]==1 and d['control']['ax'] and any(
        w["sampleTitle"] and w["displayed"] and w["sized"] for w in d['control']["windowList"]),"window control")
    for step in ("open","xed","distance","source","checkFirstLaunch"):
        require(d[step]["status"]==0,"failed "+step)
    require(not any(d["initial"][k] for k in ("workspace","index","derived","state")),"unclean initial project")
    stages=[('main',2),('distance',2),('main',1)]
    observed=[]
    last=0
    for s in d["samples"]:
        require(s["second"]>=last,"non-monotonic samples")
        last=s["second"]
        if len(s["apps"])==1 and stages and stages[0] in markers(s["apps"][0]):
            name,line=stages.pop(0)
            observed.append({"file":"Distance.swift" if name=="distance" else "main.swift","line":line,"second":last})
    require(not stages,"unconfirmed cursor or sample text "+str(stages))
    disk=d["samples"][-1]["disk"]
    require(disk["derived"]==1 and all(disk[k] for k in ("index","workspace","state")),"missing project artifacts")
    consent=[e for e in d['startup'] if e["action"]=="Confirm Never" and e["result"]==0]
    for entry in consent:
        chosen=[e for e in entry["available"] if e["type"]=="radio" and e["checked"]]
        require(len(chosen)==1 and chosen[0]["name"].startswith("Never,"),"unexpected optional service setting")
    result={"version":d["version"],"editor":observed,"disk":disk,"optionalAccessDeniedObserved":bool(consent)}
    if gui:
        run=d.get("guiBuild",{})
        require(run.get("clean")==True and run.get("pressed")==True,"Build action missing")
        require(run.get("executed")=={"status":0,"info":"Total: 42 km"},"expected GUI-built program")
        require(run["bytes"]>4096 and len(run["sha256"])==64 and run["archs"]==["arm64"],"unexpected GUI product")
        result["guiBuild"]=run
    require(d["cli"]=={"status":0,"result":{"status":0,"info":"Total: 42 km"}},"CLI result")
    result["cli"]="Total: 42 km"
    return result

def inspect(folder,gui=False):
    path=folder/'ide.json'
    raw=path.read_bytes()
    r=verify(json.loads(raw),gui)
    require('** BUILD SUCCEEDED **' in (folder/'cli.log').read_text(encoding='utf-8',errors='replace'),'missing CLI log')
    require("Xcode "+r["version"]+"\n" in (folder/"environment.txt").read_text(encoding='utf-8'),"version mismatch")
    r["observationSHA256"]=hashlib.sha256(raw).hexdigest()
    return r

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path,nargs='+')
    p.add_argument('--gui-build',action='store_true')
    p.add_argument('--save',type=Path)
    args=p.parse_args()
    reports=[inspect(x,args.gui_build) for x in args.folder]
    for item in reports:print('MAC_XCODE_CONTROL_PASS',json.dumps(item))
    if args.save:args.save.write_text(json.dumps(reports,indent=2)+'\n',encoding='utf-8')
