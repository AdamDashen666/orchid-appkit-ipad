"""Emit text-only arm64 link declarations from an authenticated Swift.org distribution.

The system supplies libswiftCore. We never ship a copy of that library. All names
come from the open source Swift runtime for the matching platform, not an Xcode SDK.
"""
import struct,re,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from retag import commands
def demand(b,msg):
    if not b: raise ValueError(msg)
def thin(data):
    if data[:4]==b"\xcf\xfa\xed\xfe": return data
    magic,n=struct.unpack_from('>II',data)
    demand(magic==0xcafebabe and 0<n<30,'unexpected fat file')
    candidates=[]
    for i in range(n):
        cpu,sub,off,size,align=struct.unpack_from(">5I",data,8+20*i)
        demand(off+size<=len(data),'slice overflow')
        if cpu==0x100000c:candidates.append((sub&0xff,off,size))
    demand(candidates,'missing ARM64 slice')
    sub,off,size=min(candidates)
    return data[off:off+size]
def exports(data,platform):
    b=thin(data)
    cmds=list(commands(b))
    [(version,size)]=[(off,n) for cmd,off,n in cmds if cmd==0x32]
    demand(struct.unpack_from('<I',b,version+8)[0]==platform,'unexpected Swift runtime platform')
    [dylib]=[off for cmd,off,n in cmds if cmd==13]
    install=b[dylib+struct.unpack_from("<I",b,dylib+8)[0]:].split(b'\0',1)[0]
    demand(install.endswith(b'/libswiftCore.dylib'),'unexpected runtime')
    [table]=[struct.unpack_from('<4I',b,off+8) for cmd,off,n in cmds if cmd==2]
    [ext]=[struct.unpack_from('<II',b,off+16) for cmd,off,n in cmds if cmd==11]
    sym,n,st,ss=table
    start,count=ext
    demand(start+count<=n and sym+16*n<=len(b) and st+ss<=len(b),'runtime symbol table bounds')
    table=b[st:st+ss]
    out=set()
    for i in range(start,start+count):
        name,kind,section,desc,value=struct.unpack_from('<IBBHQ',b,sym+16*i)
        if kind&0xf==0xf and not (kind & 0xf0) and name and name<ss:
            token=table[name:table.index(b'\0',name)]
            if re.fullmatch(rb"_[a-zA-Z0-9_$\.]+",token):
                out.add(token.decode('ascii'))
    demand('_swift_retain' in out and '_swift_release' in out and len(out)>8000, 'runtime exports incomplete')
    print('Swift.org public external definitions',platform,install,len(out))
    return out
def tbd(data,sim):
    target='arm64-ios-simulator' if sim else 'arm64-ios'
    names=sorted(exports(data,7 if sim else 2))
    head=f"""--- !tapi-tbd
tbd-version: 4
targets: [ {target} ]
install-name: '/usr/lib/swift/libswiftCore.dylib'
exports:
  - targets: [ {target} ]
    symbols: [
"""
    return (head+',\n'.join("      '"+n+"'" for n in names)+'\n    ]\n...\n').encode('ascii')
