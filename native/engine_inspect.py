"""Verify the four in-process compiler ABI functions before running any compiler.

Check the nlist, dyld export trie and actual __text address, not just string-table entries.
Reads a local open-source library or the copy inside an Orchid lab package.
"""
from pathlib import Path
import argparse,hashlib,json,struct,sys,zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from retag import commands

ABI=tuple(b"_xtool_"+k.encode() for k in ("swift_frontend_run","clang_frontend_run","lld_macho_run","compiler_engine_version"))
LIBRARIES={"/usr/lib/libobjc.A.dylib","/usr/lib/libSystem.B.dylib","/usr/lib/libc++.1.dylib",
           "/usr/lib/swift/libswiftCore.dylib","/usr/lib/swift/libswiftDarwin.dylib"}
def require(ok,message):
    if not ok:raise ValueError(message)

def trie_value(b,off,length,symbol):
    require(off>0 and length>0 and off+length<=len(b),"bad trie range")
    end=off+length
    def integer(pos,bound=end):
        v=0
        for i in range(10):
            require(pos<bound,"short trie integer")
            c=b[pos]
            pos+=1
            v|=(c&127)<<(7*i)
            if c<128:
                require(v<1<<64,"oversized trie integer")
                return v,pos
        raise ValueError("invalid ULEB128")
    at=off
    seen=set()
    while True:
        require(at not in seen and off<=at<end,"cycle or invalid trie node")
        seen.add(at)
        count,start=integer(at)
        pos=start+count
        require(pos<end,"terminal outside trie")
        if not symbol:
            require(count>0,"not an exported function")
            flags,rest=integer(start,pos)
            require(flags==0,"expected a regular, non-weak function")
            address,rest=integer(rest,pos)
            require(rest==pos,"unexpected export payload")
            return address
        edges=b[pos]
        pos+=1
        match=None
        for _ in range(edges):
            stop=b.find(b'\x00',pos,min(end,pos+16384))
            require(stop>pos,"invalid trie edge")
            part=b[pos:stop]
            child,pos=integer(stop+1)
            if symbol.startswith(part):
                require(match is None,"ambiguous trie edge")
                match=(off+child,len(part))
        require(match is not None,"missing trie export")
        at,skip=match
        symbol=symbol[skip:]

def inspect(b,platform=2,packaged=False,strict=True):
    require(len(b)>4096 and struct.unpack_from("<I",b,12)[0]==6,"expected a dynamic library")
    tables=[];tries=[];build=[];loads=[];names=[];sections=[];paths=[]
    base=None
    for c,x,n in commands(b):
        if c==25:
            if b[x+8:x+24].rstrip(b'\0')==b'__TEXT':base=struct.unpack_from('<Q',b,x+24)[0]
            count=struct.unpack_from('<I',b,x+64)[0]
            require(72+80*count<=n,'invalid sections')
            for index in range(count):
                y=x+72+80*index
                sections.append((b[y:y+16].rstrip(b'\0'),*struct.unpack_from('<QQI',b,y+32)))
        if c in (12,13,0x80000018,0x8000001f,0x80000023,0x8000001c):
            off=struct.unpack_from('<I',b,x+8)[0]
            require(12<=off<n and b'\0' in b[x+off:x+n],'bad dylib name')
            name=b[x+off:x+n].split(b'\0',1)[0].decode()
            (names if c==13 else paths if c==0x8000001c else loads).append(name)
        if c==2:tables.append(struct.unpack_from('<IIII',b,x+8))
        if c==0x32:build.append(struct.unpack_from('<III',b,x+8))
        if c==0x80000033:tries.append(struct.unpack_from('<II',b,x+8))
        if c in (0x22,0x80000022):
            pair=struct.unpack_from('<II',b,x+40)
            if pair[1]:tries.append(pair)
    require(len(build)==1 and build[0][:2]==(platform,16<<16),'wrong compiler platform or deployment target')
    require(len(names)==1 and names[0].endswith('/OrcCC.framework/OrcCC' if packaged else 'libXToolCompilerEngine.dylib'),'wrong library ID')
    if packaged:require(names[0]=='@rpath/OrcCC.framework/OrcCC','unexpected compiler install name')
    if strict:
        require(set(loads)==LIBRARIES and len(loads)==len(LIBRARIES),'unexpected compiler dependencies '+str(loads))
        require(not paths,'unexpected runtime search paths')
    require(len(tables)==1 and len(tries)==1 and base is not None,'missing binary tables')
    offset,count,strings,size=tables[0]
    require(offset+count*16<=len(b) and strings+size<=len(b),'invalid symbol ranges')
    found={}
    for i in range(count):
        entry=offset+16*i
        key,kind,section,flags,addr=struct.unpack_from('<IBBHQ',b,entry)
        require(key<size,'invalid symbol offset')
        if b[strings+key:strings+key+7]!=b'_xtool_':continue
        end=b.find(b'\0',strings+key,strings+size)
        require(end>strings+key,'short symbol')
        name=bytes(b[strings+key:end])
        if name not in ABI:continue
        require(name not in found and kind==0xf and 0<section<=len(sections),'entry is not a defined external')
        sec,lo,width,start=sections[section-1]
        require(sec==b'__text' and lo<=addr<lo+width and start+width<=len(b) and addr%4==0,'entry outside text')
        require(trie_value(b,*tries[0],name)+base==addr,'export and nlist disagree')
        found[name]=addr
    require(set(found)==set(ABI) and len(set(found.values()))==4,'missing or repeated compiler entry')
    (tag,addr,length,pos),=[s for s in sections if s[0]==b'__text']
    return dict(sha256=hashlib.sha256(b).hexdigest(),text=hashlib.sha256(memoryview(b)[pos:pos+length]).hexdigest(),
                textBytes=length,abi={k.decode():v for k,v in found.items()},dependencies=loads,installName=names[0],
                runpaths=paths,platform=platform,minimumOS=build[0][1],sdk=build[0][2])

def read(path):
    if path.suffix in ('.ipa','.zip'):
        with zipfile.ZipFile(path) as z:
            names=[n for n in z.namelist() if n.endswith('/OrcCC.framework/OrcCC') or n=='libXToolCompilerEngine.dylib']
            require(len(names)==1 and z.getinfo(names[0]).file_size<330000000,'unexpected compiler bundle')
            return z.read(names[0]),names[0].endswith('/OrcCC')
    require(path.stat().st_size<330000000,'unexpected library size')
    return path.read_bytes(),False

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('artifacts',nargs='+',type=Path)
    parser.add_argument('--report',type=Path)
    parser.add_argument('--review-libraries',action='store_true',help='inspect dependency differences without accepting new inputs into a build')
    args=parser.parse_args()
    results={}
    for path in args.artifacts:
        binary,wrapped=read(path)
        results[path.name]=inspect(binary,packaged=wrapped,strict=not args.review_libraries)
        print("COMPILER_EXPORTS_CONFIRMED",path.name,results[path.name]['text'],results[path.name]['abi'])
    if len(results)>1:require(len({v["text"] for v in results.values()})==1,"machine code differs")
    if args.report:args.report.write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8')
