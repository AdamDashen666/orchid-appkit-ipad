"""Change LC_BUILD_VERSION of our thin arm64 lab probe. Then re-sign on macOS."""
import struct,sys
from pathlib import Path
def commands(b):
    if len(b)<32 or struct.unpack_from("<II",b)!=(0xfeedfacf,0x100000c):
        raise ValueError("expected thin ARM64")
    n,size=struct.unpack_from("<II",b,16)
    off,end=32,32+size
    if end>len(b):raise ValueError("truncated commands")
    for _ in range(n):
        cmd,length=struct.unpack_from("<II",b,off)
        if length<8 or length%8 or off+length>end:raise ValueError("invalid cmdsize")
        yield cmd,off,length
        off+=length
    if off!=end:raise ValueError("command count mismatch")
def version(text):
    a,b,c=(list(map(int,text.split(".")))+[0,0])[:3]
    return a<<16|b<<8|c
if __name__=="__main__":
    src,dest,platform,sdk,*extra=sys.argv[1:]
    if extra not in ([],['17.0'],['18.0']):raise ValueError('unknown deployment target')
    minimum=extra[0] if extra else '17.0'
    assert Path(src).name=="MacProbe-mac" and Path(dest).name=="MacProbe"
    b=bytearray(Path(src).read_bytes())
    [pos]=[x for c,x,l in commands(b) if c==0x32 and l>=24]
    assert struct.unpack_from("<I",b,pos+8)[0]==1
    struct.pack_into("<III",b,pos+8,{"ios":2,"iossimulator":7}[platform],version(minimum),version(sdk))
    Path(dest).write_bytes(b)
