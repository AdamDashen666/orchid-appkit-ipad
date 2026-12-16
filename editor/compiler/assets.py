"""Fetch only the pinned open-source WASI tools. Verify even an offline cache."""
from pathlib import Path
import gzip,hashlib,json,tarfile,urllib.request,sys,shutil,time
from concurrent.futures import ThreadPoolExecutor

base="https://github.com/tothambrus11/swift-toolchain-wasm/releases/download/swift-6.3.3-wasm-4/"
sdk="swift-6.3.3-RELEASE_wasm.artifactbundle.tar.gz"
assets={
"swift-frontend-lsp.wasm.gz":("cf83817346e5f74655f82b917a49741e4a086d9199b74ca5dd94d8ac8441c9e5","052959f2742549b5f78cac5ed1c0594d0b172650e11d00558bae305d55003e67"),
"swift-sysroot-core.tar.gz":("4cdb582ec83872c7af75408860d4a40ada2a4af50088a790bf3749a1bb358d1b","d2e53f66e32b4e35f43ecfaefa6319b31149711407bf85d828e2724b5541dc4f"),
"wasm-ld.wasm.gz":("5d72014322378554c0b063c11cc4897025d054d56e42b955b3345d3c74dc6a17","00a8d674564664c694dbdc958b915744862a7751a9b1ed48fd68ac2b3c41ec12"),
"SwiftMacroPlugins.wasm.gz":("9d3476d0109e35c2c7bd2a6bcf84fe9b0d735ba485895bf195fcc2a4b95c1679","dd9be7c4aeb9f50705c2260408fd184c7549ed5856c48cb1ae74b0678fcadfcb"),
sdk:("cabfa08b73bb8ac783927ecd15fa386e99d0c139c5f232445067bcf58379cae7",None)
}
extra="foundation.tar.gz"

def sha(data):return hashlib.sha256(data).hexdigest()
def fetch(root,name):
    path=root/name
    url=base+name if name!=sdk else "https://download.swift.org/swift-6.3.3-release/wasm-sdk/swift-6.3.3-RELEASE/"+name
    if path.exists() and sha(path.read_bytes())==assets[name][0]:return
    print('Downloading',name,flush=True)
    for attempt in range(3):
        temp=path.with_suffix(".partial")
        try:
            with urllib.request.urlopen(url,timeout=150) as response, temp.open("wb") as dest:shutil.copyfileobj(response,dest)
            if sha(temp.read_bytes())!=assets[name][0]:raise ValueError("wrong digest for "+name)
            temp.replace(path)
            return
        except Exception as error:
            print('Failed:',name,'attempt',attempt+1,type(error).__name__,flush=True)
            if attempt==2:raise
            time.sleep(3*(attempt+1))

def pack(root):
    # Include the missing standard WASI Foundation archives in their original
    # SDK layout. No private frameworks, Xcode libraries or Apple device SDKs.
    with tarfile.open(root/sdk) as archive,(root/extra).open("wb") as dest:
        with gzip.GzipFile(filename="",fileobj=dest,mode="wb",mtime=0,compresslevel=6) as gz:
            with tarfile.open(fileobj=gz,mode="w|",format=tarfile.GNU_FORMAT) as layer:
                count=0
                for item in sorted(archive,key=lambda m:m.name):
                    if not item.isfile() or "/swift_static/wasi/" not in item.name:continue
                    relative=item.name.split("/swift_static/wasi/")[-1]
                    if not relative.startswith(("Foundation","_Foundation","libFoundation","lib_Foundation")):continue
                    assert ".." not in relative and not relative.startswith("/")
                    info=tarfile.TarInfo("swift/lib/swift_static/wasi/"+relative)
                    info.size=item.size
                    layer.addfile(info,archive.extractfile(item));count+=1
                assert count>=16
    print("Foundation files",count)

def main(root):
    root.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:list(pool.map(lambda f:fetch(root,f),assets))
    pack(root)
    meta={"release":"swift-6.3.3-wasm-4","assets":[]}
    for name in [*assets,extra]:
        if name==sdk:continue
        data=(root/name).read_bytes()
        raw=gzip.decompress(data)
        entry=dict(gz=name,gzSha256=sha(data),sha256=sha(raw),gzBytes=len(data),bytes=len(raw))
        if name in assets:
            if (entry["gzSha256"],entry["sha256"])!=assets[name]:raise ValueError(name+" digest")
        if name==extra and entry['sha256']!='281c68555fb4290bef55c0489e7733825c5e0758f65d82b83a846d17e2e47954':raise ValueError('Foundation layer contents')
        print(name,len(data),len(raw),entry["sha256"])
        meta["assets"].append(entry)
        del raw
    (root/"manifest.json").write_text(json.dumps(meta,indent=2)+"\n",encoding="utf8")

if __name__=="__main__":main(Path(sys.argv[1]))
