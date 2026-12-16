import subprocess,sys,re
from pathlib import Path
exe=Path(sys.argv[1])
assert exe.name=="MacProbe"
args=[]
for line in subprocess.check_output(["otool","-L",str(exe)],text=True).splitlines()[1:]:
    old=line.split()[0]
    new=re.sub(r"\.framework/Versions/[^/]+/",".framework/",old)
    if new.endswith("/AppKit.framework/AppKit"):
        new="@rpath/AppKitShim.framework/AppKitShim"
    if new!=old:
        args+=["-change",old,new]
assert "@rpath/AppKitShim.framework/AppKitShim" in args
subprocess.run(["install_name_tool",*args,"-add_rpath","@executable_path/Frameworks",str(exe)],check=True)
