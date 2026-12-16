"""Select open-source Swift modules, never SDK overlays, from the official release package.
Read-only XAR / old ASCII CPIO reader. Does not run an installer. Does not unpack executables.
"""
from pathlib import Path
import gzip,hashlib,io,json,os,re,sys,stat,zlib,struct
import xml.etree.ElementTree as ET
TAG="swift-6.3.2-RELEASE"
NAME=TAG+"-osx.pkg"
URL="https://download.swift.org/swift-6.3.2-release/xcode/"+TAG+"/"+NAME
SHA256="3dd8da736318b6f0a5d7c01b039dd8511f7994cababf9b10534dce1b19ccdca7"
def require(b,reason):
    if not b:raise ValueError(reason)
def payload(f):
    magic,header,fmt,cs,us,algo=struct.unpack(">IHHQQI",f.read(28))
    require(magic==0x78617221 and header==28 and fmt==1 and 0<cs<65536 and us<100000,"unexpected XAR")
    toc=zlib.decompress(f.read(cs))
    root=ET.fromstring(toc)
    offset,=[int(s.findtext("data/offset")) for s in root.iter("file") if s.findtext("name")=="Payload" and s.find("data") is not None]
    f.seek(header+cs+offset)
    return gzip.GzipFile(fileobj=f)
def members(g):
    while True:
        h=g.read(76)
        require(len(h)==76 and h[:6]==b'070707','bad cpio header')
        size,n,mode=int(h[65:76],8),int(h[59:65],8),int(h[18:24],8)
        require(1<=n<=2048 and size<2000000000,'cpio bounds')
        name=g.read(n)[:-1].decode()
        if name=="TRAILER!!!":break
        if name.startswith(("./usr/lib/swift/","./usr/lib/clang/")) and size and stat.S_ISREG(mode):
            kind=match(name)
            if kind:
                require(size<48000000,'module too large')
                data=g.read(size)
                require(len(data)==size,"short read")
                if kind.endswith('/libswiftCore.dylib'):
                    from swift_tbd import tbd
                    yield kind.replace(".dylib",".tbd"),tbd(data,kind.startswith("iphonesimulator/"))
                    continue
                yield kind,data
                continue
        while size:
            data=g.read(min(size,2**20))
            require(data,"truncated package")
            size-=len(data)
def match(name):
    name=name.removeprefix('./usr/lib/swift/')
    if name in {"iphoneos/libswiftCore.dylib","iphonesimulator/libswiftCore.dylib"}:return name
    if re.fullmatch(r'(iphoneos|iphonesimulator)/(Swift|_Concurrency|_StringProcessing|_SwiftConcurrencyShims|_Builtin_float|SwiftOnoneSupport|_RegexParser)\.swiftmodule/arm64-apple-ios(-simulator)?\.(swiftmodule|swiftinterface)',name):return name
    if re.fullmatch(r'embedded/Swift\.swiftmodule/arm64-apple-(none-macho|ios)\.swiftmodule',name):return name
    if re.fullmatch(r'shims/[a-zA-Z0-9_-]+\.(h|modulemap)',name):return name
    return None
def digest_file(f):
    h=hashlib.sha256()
    while True:
        data=f.read(4*1024*1024)
        if not data:break
        h.update(data)
    f.seek(0)
    return h.hexdigest()
def extract(path,dest):
    with path.open('rb') as f:
        require(digest_file(f)==SHA256,"invalid official Swift archive SHA-256")
        files={}
        with payload(f) as g:
            for name,data in members(g):
                p=dest/name
                p.parent.mkdir(exist_ok=True,parents=True)
                require(name not in files,"duplicate module")
                p.write_bytes(data)
                files[name]={"size":len(data),"sha256":hashlib.sha256(data).hexdigest()}
                print(name,len(data))
    require('iphoneos/Swift.swiftmodule/arm64-apple-ios.swiftinterface' in files,'no Swift module')
    (dest/'manifest.json').write_text(json.dumps(files,indent=2,sort_keys=True))
    print('Module total',sum(v['size'] for v in files.values()))
def validate(folder):
    lock=json.loads(Path(__file__).with_name('stdlib-lock.json').read_bytes())
    for name,entry in lock.items():
        data=(folder/name).read_bytes()
        require(len(data)==entry['size'] and hashlib.sha256(data).hexdigest()==entry['sha256'],'module verification failed '+name)
    print('Verified',len(lock),'open source Swift module files')
if __name__=="__main__":
    dest=Path(sys.argv[2])
    if sys.argv[1]!="--check":extract(Path(sys.argv[1]),dest)
    validate(dest)
