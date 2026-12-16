from pathlib import Path
import json,subprocess
def read(name,key):
    return json.loads(Path("work/"+name+".json").read_bytes())[key]
types=read("types","devicetypes")
runtimes=read("runtimes","runtimes")
devices=read("available","devices")
alltypes=[t for t in types if "iPad Pro" in t["name"] and "(M4)" in t["name"]]
assert alltypes,"No iPad Pro M4 device type installed"
choices=sorted([k for k in runtimes if k["isAvailable"] and k["identifier"].split(".")[-1].startswith("iOS-")],key=lambda x:tuple(map(int,x["version"].split("."))),reverse=True)
for ver in choices:
    which=ver["identifier"]
    for spec in sorted(alltypes,key=lambda x:x["name"]):
        available=[d for d in devices.get(which,[]) if d["name"]==spec["name"]]
        if available:udid=available[0]["udid"]
        else:
            result=subprocess.run(["xcrun","simctl","create","M4 Orchid Lab",spec["identifier"],which],text=True,capture_output=True)
            if result.returncode:
                print(spec["name"],which,result.stderr[:300]);continue
            udid=result.stdout.strip()
        print("RUNTIME",spec["name"],ver["version"],udid)
        Path("work/device.txt").write_text(udid)
        Path("out/selected.json").write_text(json.dumps({"device":spec["name"],"deviceType":spec["identifier"],"runtime":ver["version"],"runtimeID":which},indent=2))
        raise SystemExit
raise RuntimeError("No compatible iPad Pro M4 runtime")
