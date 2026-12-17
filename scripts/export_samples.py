"""Recreate the test inputs from an Orchid experiment using only our own source files.
Use a fresh path. No signing materials, project user state, generated programs or external content.
"""
from pathlib import Path
import argparse,hashlib,json,zipfile

BASE={'Score.swift','Window.m','Excluded.swift','Orchard.xcodeproj/project.pbxproj',
      'Orchard.xcodeproj/xcshareddata/xcschemes/Orchard.xcscheme'}
TRAIL={'main.swift','Support/Distance.swift','Excluded.swift','TrailStats.xcodeproj/project.pbxproj',
       'TrailStats.xcodeproj/xcshareddata/xcschemes/TrailStats.xcscheme'}
PULSE={'Pulse.xcodeproj/project.pbxproj','Pulse.xcodeproj/xcshareddata/xcschemes/Pulse.xcscheme',
       'Sources/Water.swift','Sources/Excluded.swift','Sources/Support/Controls.m',
       'Sources/Support/Progress.c','Sources/Support/Canvas.swift'}

def require(ok,why):
    if not ok:raise ValueError(why)
def sha(raw):return hashlib.sha256(raw).hexdigest()

def subset(path,base,names):
    with zipfile.ZipFile(path) as z:
        entries=[i for i in z.infolist() if i.filename.startswith(base) and not i.is_dir()]
        expected={base+k for k in names}
        require({e.filename for e in entries}==expected and len(entries)==len(names) and
                all(0<i.file_size<=262144 and i.external_attr>>28!=10 for i in entries),'unexpected project contents')
        return {e.filename[len(base):]:z.read(e) for e in entries}

def generate(folder,target,inputs=None):
    data={'DailyMeasure.swift':b'print(6 * 7)\n'}
    orchard=subset(folder/'Orchard-project.zip','Orchard/',BASE)
    require(orchard==subset(folder/'Orchid-resign.ipa','Payload/Orchid.app/Native/Examples/',BASE),'different built-in example')
    orchard['Score.swift']=(Path(__file__).resolve().parents[1]/'native/Updated.swift').read_text(encoding='utf8').encode()
    data.update({'Field Notes/'+k:v for k,v in orchard.items()})
    seed={k:sha(v) for k,v in data.items()}
    if inputs:
        refs=sorted(inputs.glob('Import-*/seed.json'))
        require(refs and all(json.loads(p.read_bytes())==seed for p in refs),'imported example mismatch')
    def include(dst,file,base,names):
        for key,value in subset(folder/file,base,names).items():data[dst+'/'+key]=value
    include('TrailStats','TrailStats-project.zip','Template/',TRAIL)
    include('Pulse','Pulse-project.zip','Pulse/',PULSE)
    include('Expedition','Expedition-workspace.zip','Expedition/',
            {'Orchard/'+k for k in BASE}|{'Trails/'+k for k in TRAIL}|{'Expedition.xcworkspace/contents.xcworkspacedata'})
    require(len(data)==29,'missing example')
    for path,raw in data.items():
        s=raw.decode('utf8')
        require(not any(k in s for k in ['PBXShellScriptBuildPhase','/Users/runner/','DEVELOPMENT_TEAM = ']),
                'unexpected host or build phase in '+path)
    with zipfile.ZipFile(target,'x') as z:
        for key in sorted(data):
            info=zipfile.ZipInfo('Orchid-Examples/'+key,(2026,12,17,0,0,0))
            info.create_system=3
            info.external_attr=0o100644<<16
            z.writestr(info,data[key],compress_type=zipfile.ZIP_STORED)
    require(subset(target,'Orchid-Examples/',set(data))==data,'round trip failed')
    print('EXAMPLE_ARCHIVE_PASS',len(data),'files',len(seed),'import fixtures',sha(target.read_bytes()))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('editor',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--imports',type=Path)
    args=p.parse_args()
    generate(args.editor,args.output,args.imports)
