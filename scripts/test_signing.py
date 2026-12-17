"""Regression against an ad-hoc lab package. No signing materials needed."""
from pathlib import Path
import sys,zipfile,tempfile,copy
from compare_signing import snapshot,compare

def denied(fn,expected):
    try:fn()
    except ValueError as e:
        if expected not in str(e):raise
        print("Correctly rejected:",e)
        return
    raise AssertionError("negative control unexpectedly accepted")

def main(path):
    baseline=snapshot(path)
    compare(baseline,baseline)
    denied(lambda:snapshot(path,True),"must be personally signed")
    with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory() as td:
        cases=[
                ("Compiler/boot.html","resource integrity mismatch"),
                ("Orchid","code hash mismatch"),
                ("Frameworks/AppKitShim.framework/AppKitShim","resource integrity mismatch")]
        engine="Frameworks/OrcCC.framework/OrcCC"
        if "Payload/Orchid.app/"+engine in z.namelist():
            cases.append((engine,"resource integrity mismatch"))
        service="Frameworks/OrchidPlan.framework/OrchidPlan"
        if "Payload/Orchid.app/"+service in z.namelist():
            cases.append((service,"resource integrity mismatch"))
        for index,(name,reason) in enumerate(cases):
            variant=Path(td)/("negative-"+str(index)+".ipa")
            with zipfile.ZipFile(variant,"w",compression=zipfile.ZIP_STORED) as dest:
                for member in z.infolist():
                    data=z.read(member)
                    if member.filename=="Payload/Orchid.app/"+name:
                        altered=bytearray(data)
                        altered[8192]^=1
                        data=bytes(altered)
                    # Reuse permissions. Skip recompressing a complete compiler per
                    # negative fixture, which can dominate the offline review.
                    dest.writestr(copy.copy(member),data,compress_type=zipfile.ZIP_STORED)
            denied(lambda:snapshot(variant),reason)
        # Use separate archives so the checker sees only one change per case.
        import shutil
        for name,reason in [
            ("Payload/Orchid.app/Frameworks/AppKitShim.framework/Extra.txt","resource not covered"),
            ("Payload/Orchid.app/Frameworks/Extra.framework/Extra","unexpected framework list"),
            ("Payload/Other.app/Other","unexpected second payload")]:
            extra=Path(td)/"extra.ipa"
            shutil.copyfile(path,extra)
            with zipfile.ZipFile(extra,"a") as dest:
                dest.writestr(name,b"extra entry")
            denied(lambda:snapshot(extra),reason)
        denied(lambda:compare(baseline,({**baseline[0],"ent":{"com.apple.security.cs.allow-jit":True}},*baseline[1:])),"restricted capability")
        denied(lambda:compare(baseline,({**baseline[0],"sections":{}},*baseline[1:])),"mismatch: sections")
    print("SIGNING_CONTROLS_PASS")
if __name__=="__main__":main(Path(sys.argv[1]))
