"""Observe code files used by the stock Mac IDE on a clean hosted Mac.
Only the sample project is opened. Save bundle-relative Mach-O metadata, never
application files, process memory, command arguments or unrelated open files.
"""
from pathlib import Path
import hashlib,json,os,re,struct,subprocess
from loader import tool,imports,require
from retag import commands
from additional import MAIN,IDE,sha
from sdk_types import app_version

ENTRY='MacOS/Xcode'
KIT='Frameworks/IDEKit.framework/Versions/A/IDEKit'
ARM=0x100000c
def selected(file):
    """Read the ARM Mach header and commands. No temporary slices or executable copies."""
    with file.open('rb') as f:
        head=f.read(8)
        if len(head)<8:return None
        magic,count=struct.unpack('>II',head)
        if magic in (0xcafebabe,0xcafebabf):
            if not 0<count<=100:return None
            fmt='>IIIII' if magic==0xcafebabe else '>IIQQII'
            rows=[struct.unpack(fmt,f.read(struct.calcsize(fmt))) for _ in range(count)]
            arm=[r for r in rows if r[0]==ARM]
            if not arm:return None
            _,_,offset,length,*_=min(arm,key=lambda r:r[1]&255)
            require(length>32 and offset+length<=file.stat().st_size,'invalid slice')
            f.seek(offset)
        elif magic==0xcffaedfe:f.seek(0)
        else:return None
        head=f.read(32)
        if len(head)!=32:return None
        magic,cpu,sub,kind,count,size=struct.unpack_from('<6I',head)
        if magic!=0xfeedfacf or cpu!=ARM or kind not in (2,6,8):return None
        require(0<count<12000 and size<=2**22,'invalid commands')
        content=head+f.read(size)
        build=[]
        for cmd,pos,n in commands(content):
            if cmd==0x32 and n>=24:build.append(struct.unpack_from('<I',content,pos+8)[0])
            if cmd in (0x24,0x25,0x2f,0x30):build.append({0x24:1,0x25:2,0x2f:3,0x30:4}[cmd])
        return dict(arch='arm64e' if sub&255==2 else 'arm64',filetype=kind,platforms=build,
                    commands=count,header=hashlib.sha256(content).hexdigest())

def lines(*args):
    return subprocess.run(list(map(str,args)),timeout=18,capture_output=True,check=True,
                          text=True,errors='replace').stdout.splitlines()

class Activity:
    def __init__(self,app):
        require(os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and os.environ.get('GITHUB_ACTIONS')=='true'
            and app.parent==Path('/Applications') and re.fullmatch(r'Xcode[A-Za-z0-9_.+-]*\.app',app.name)
            and app_version(app)=='27.3' and app.resolve()==app,'unknown runner or app')
        self.root=app/'Contents'
        self.output=Path('out/activity.json')
        self.pid=None
        self.cache={}
        self.items={}
        self.frames=[]
        self.processes=[]
        self.initial=[sha(self.root/k) for k in (ENTRY,KIT)]
        require(self.initial==[MAIN,IDE],'different launcher or IDEKit')
        self.store()
    def store(self):
        data=dict(version='27.3',pid=self.pid,originals=self.initial,frames=self.frames,
                  entries=self.items,tools=self.processes)
        self.output.write_text(json.dumps(data,sort_keys=True,indent=2)+'\n')
    def code(self,file):
        if not file.startswith(str(self.root)+'/'):return None
        if file in self.cache:return self.cache[file]
        path=Path(file).resolve()
        if not path.is_file() or self.root not in path.parents:return None
        rel=str(path.relative_to(self.root))
        if not re.fullmatch(r'[a-zA-Z0-9_./+ @()-]+',rel):return None
        if rel not in self.items:
            row=selected(path)
            if not row:
                self.cache[file]=None
                return None
            self.items[rel]=row
        self.cache[file]=rel
        return rel
    def tick(self,stage='during'):
        paths=[]
        for row in lines('ps','-axww','-o','pid=,ppid=,comm='):
            columns=row.strip().split(None,2)
            if len(columns)!=3 or not columns[0].isdigit() or not columns[1].isdigit():continue
            key=self.code(columns[2])
            if key:paths.append([int(columns[0]),int(columns[1]),key])
        self.processes.append(dict(stage=stage,selected=sorted(paths)))
    def take(self,stage,sec):
        pid,=lines('pgrep','-x','Xcode')
        require(pid.isdigit() and (self.pid is None or int(pid)==self.pid),'IDE process changed')
        self.pid=int(pid)
        records=lines('/usr/sbin/lsof','-nP','-a','-p',pid,'-d','txt','-Fn')
        mapped=set()
        for row in records:
            if not row.startswith('n/'):continue
            key=self.code(row[1:])
            if key:mapped.add(key)
        require('p'+pid in records and ENTRY in mapped and KIT in mapped,'positive Mac file controls failed')
        self.frames.append(dict(stage=stage,second=sec,pid=self.pid,images=sorted(mapped)))
        self.tick(stage)
        self.store()
        print('ACTIVITY_FRAME',stage,sec,self.pid,len(mapped),flush=True)
    def finish(self):
        require([r['stage'] for r in self.frames]==['xed','distance','source','build'],'missing activity frame')
        require([sha(self.root/k) for k in (ENTRY,KIT)]==self.initial,'changed host')
        print('ACTIVITY_MEASURE',len(self.items),len(self.processes),flush=True)
        for i,(key,row) in enumerate(sorted(self.items.items())):
            path=self.root/key
            require(selected(path)==row,'changed file header')
            row['sha']=sha(path)
            nm=tool('nm','-arch',row['arch'],'-um',path)
            row['appkit']=sorted({s for provider,s,weak in imports(nm) if provider=='AppKit' and not weak})
            if i%50==0:self.store()
        self.store()
        print('ACTIVITY_COMPLETE',len(self.items),hashlib.sha256(self.output.read_bytes()).hexdigest(),flush=True)
