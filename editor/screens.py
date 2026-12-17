import json,shutil,sys
from pathlib import Path
root=Path(sys.argv[1] if len(sys.argv)>1 else "work/attachments")
manifest=json.loads((root/"manifest.json").read_text())
for case in manifest:
    for item in case.get("attachments",[]):
        name=item.get("suggestedHumanReadableName","")
        print("attachment",name,item.get("exportedFileName"))
        for target in ("Components","Keep-Changes","Save-Copy","Folder-Observation","Pick-One","Pick-Folder","File-Tree","File-Filter","Workspace","Member-WASI","Member-IPA","Pulse-Project","Xcode-Water","Orchid-Water","Water","Swift-Output","Multi-File","Swift-Error","Split","Failure","App-Project","Project","Completion","Foundation","Testing","Export","Definition","Diagnostic","Native","Compiler-Error","Xcode-49","Orchid-49","Updated-52","Rebuilt","Build-Error"):
            if target in name:
                shutil.copy2(root/item["exportedFileName"],"out/"+target+".png")
                break
