"""Bounded parser for a subset of the Mac NIBArchive interface format.
Only converts the signed lab fixture's two named actions and menu outlet.
No archived classes are instantiated, no serialized code is run.
"""
from pathlib import Path
import json,struct,sys,plistlib
from collections import namedtuple
Ref=namedtuple("Ref","index")
def require(ok,why):
    if not ok:raise ValueError(why)
class Stream:
    def __init__(self,b):
        self.data=memoryview(b)
        self.pos=0
    def get(self,n):
        require(0<=n<=len(self.data)-self.pos,'truncated field')
        data=self.data[self.pos:self.pos+n]
        self.pos+=n
        return bytes(data)
    def var(self):
        result=0
        for shift in range(0,35,7):
            x=self.get(1)[0]
            result|=(x&127)<<shift
            if x&128:return result
        raise ValueError('overlong number')
    def field(self):
        k=self.get(1)[0]
        if k in (0,1,2,3):return int.from_bytes(self.get(1<<k),'little',signed=True)
        if k in (4,5):return k==5
        if k==6:return struct.unpack('<f',self.get(4))[0]
        if k==7:return struct.unpack('<d',self.get(8))[0]
        if k==8:return self.get(self.var())
        if k==9:return None
        if k==10:return Ref(int.from_bytes(self.get(4),'little'))
        raise ValueError('unknown field '+str(k))
    def end(self):
        require(self.pos==len(self.data),'trailing data')
class Menu:
    def __init__(self,data):
        require(50<=len(data)<=1048576 and data[:10]==b'NIBArchive','unexpected interface format')
        version,encoder,n,a,k,b,v,c,m,d=struct.unpack_from('<10I',data,10)
        require(version==1 and 0<n<=6000 and k<=3000 and v<=40000 and m<=512 and 50<=a<b<c<d<len(data),'invalid table layout')
        s=Stream(data[d:])
        classes=[]
        for _ in range(m):
            length=s.var()
            s.get(4*s.var())
            name=s.get(length)
            require(name.endswith(b'\0'),'class name suffix')
            classes.append(name[:-1].decode('utf-8'))
        s.end()
        s=Stream(data[b:c])
        keys=[s.get(s.var()).decode('utf-8') for _ in range(k)]
        s.end()
        s=Stream(data[c:d])
        values=[]
        for _ in range(v):
            index=s.var()
            require(index<k,'bad key')
            value=s.field()
            require(not isinstance(value,Ref) or value.index<n,'bad reference')
            values.append((keys[index],value))
        s.end()
        s=Stream(data[a:b])
        self.objs=[]
        for _ in range(n):
            cl,first,size=s.var(),s.var(),s.var()
            require(cl<m and first+size<=v,'bad object')
            self.objs.append((classes[cl],values[first:first+size]))
        s.end()
    def get(self,r,kind,key):
        require(isinstance(r,Ref) and self.objs[r.index][0]==kind,'expected '+kind)
        values=[x for k,x in self.objs[r.index][1] if k==key]
        require(len(values)==1,'ambiguous or missing '+kind+'.'+key)
        return values[0]
    def string(self,r):
        return self.get(r,'NSString','NS.bytes').decode('utf-8')
    def find(self,kind):
        return [Ref(i) for i,(c,fields) in enumerate(self.objs) if c==kind]
    def links(self,kind):
        for r in self.find(kind):
            if not any(k=='NSDestination' for k,v in self.objs[r.index][1]):continue
            yield (self.get(r,kind,'NSSource'),self.get(r,kind,'NSDestination'),self.string(self.get(r,kind,'NSLabel')))
    def convert(self):
        app=self.get(self.get(Ref(0),'NSObject','IB.objectdata'),'NSIBObjectData','NSRoot')
        require(self.string(self.get(app,'NSCustomObject','NSClassName'))=='NSApplication','not an application archive')
        connections=list(self.links('NSNibOutletConnector'))
        delegate,=[target for source,target,label in connections if source==app and label=='delegate']
        name=self.string(self.get(delegate,'NSCustomObject','NSClassName'))
        require(name=='StudioMenuDelegate','unsupported menu delegate')
        menu,=[target for source,target,label in connections if source==delegate and label=='fileCommands']
        title=self.string(self.get(menu,'NSMenu','NSTitle'))
        items=self.get(menu,'NSMenu','NSMenuItems')
        commands=[]
        for k,item in self.objs[items.index][1]:
            if k!='UINibEncoderEmptyKey':continue
            action,=[sel for owner,dest,sel in self.links('NSNibControlConnector') if item==owner and dest==delegate]
            require(action in {'openSample:','countLines:'},'unsupported menu action')
            commands.append({'title':self.string(self.get(item,'NSMenuItem','NSTitle')),
                             'key':self.string(self.get(item,'NSMenuItem','NSKeyEquiv')),'action':action})
        require(len(commands)==2 and len(set(item['action'] for item in commands))==2,'missing menu commands')
        return dict(delegate=name,outlet='fileCommands',title=title,items=commands)
def test(data):
    local=Menu(data).convert()
    require([k['key'] for k in local['items']]==['o','l'],'wrong key equivalents')
    for m in (data[:39], data[:-1], data.replace(b'openSample:',b'showSample:'),data.replace(b'fileCommands',b'fileCommandz'),
              data.replace(b'StudioMenuDelegate',b'StudioMenuDelegatX')):
        try:Menu(m).convert()
        except (IndexError,ValueError):pass
        else:raise ValueError('accepted altered menu')
    print('MENU_PARSER_PASS',len(data),len(Menu(data).objs),'objects, 5 negative controls')
    return local
if __name__=='__main__':
    data=test(Path(sys.argv[1]).read_bytes())
    print(json.dumps(data,indent=2))
    if len(sys.argv)>2:Path(sys.argv[2]).write_bytes(plistlib.dumps(data))
