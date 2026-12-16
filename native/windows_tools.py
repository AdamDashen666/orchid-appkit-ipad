"""Extract just two compilers and their runtime dependencies from the signed Swift.org release.
Does not run the installer, MSI packages, post-install scripts or modify PATH.
Hash-pinned CAB identifiers correspond only to the declared Windows x64 release.
"""
from pathlib import Path
import argparse,hashlib,json,shutil,sys,subprocess,tempfile,struct,zipfile,os
from stdlib import digest_file,require
from stdlib import URL as STD_URL,SHA256 as STD_SHA
SWIFT_URL='https://download.swift.org/swift-6.3.2-release/windows10/swift-6.3.2-RELEASE/swift-6.3.2-RELEASE-windows10.exe'
SWIFT_SHA='f5158308a937c0e9cbaa538993f7c2e46bd77ce56f271659f7a0629e6037092e'
RC='apple-codesign-0.29.0-x86_64-pc-windows-msvc'
RC_URL='https://github.com/indygreg/apple-platform-rs/releases/download/apple-codesign/0.29.0/'+RC+'.zip'
RC_SHA='54bb500e2da7a8de02fcae0f331d1cac6e6d7173b4281042ff9c528ba3159aaa'
RC_EXE='4763d9e8a66a01a5cff91ad77071ec8a7032f2ebd103ba78fccddab397bb5dea'
LOCK=json.loads(Path(__file__).with_name('windows-tools.json').read_bytes())
def verify(path,expected):
    with path.open('rb') as f:
        require(digest_file(f)==expected,'SHA-256 mismatch for '+path.name)
    print('VERIFIED',path.name,expected,flush=True)
def acquire(url,cache,digest):
    cache.mkdir(exist_ok=True,parents=True)
    dst=cache/url.split('/')[-1]
    if not dst.exists():
        with tempfile.TemporaryDirectory(dir=cache) as stage:
            new=Path(stage)/dst.name
            subprocess.run(['curl.exe','--proto','=https','--proto-redir','=https','--fail','-L','--retry','3','--connect-timeout','30','--max-time','1200','-sS','-o',str(new),url],check=True)
            verify(new,digest)
            new.rename(dst)
    return dst
def extract(path,dest,seven):
    verify(path,SWIFT_SHA)
    require(path.stat().st_size==1760190672,'unexpected file size')
    shell=shutil.which('pwsh.exe') or shutil.which('powershell.exe')
    require(shell,'PowerShell is required to verify the publisher')
    subprocess.run([shell,'-NoProfile','-NonInteractive','-Command',
        "$s=Get-AuthenticodeSignature -LiteralPath $env:ORCHID_SWIFT_EXE; if($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notlike 'CN=Apple Inc.,*') { throw 'Apple installer signature verification failed' }; Write-Output 'WIN_AUTHENTICODE_PASS Apple Inc.'"],
        env={**os.environ,'ORCHID_SWIFT_EXE':str(path.resolve())},check=True,timeout=240)
    with tempfile.TemporaryDirectory(dir=dest) as temp:
        stage=Path(temp)
        cab=stage/'tools.cab'
        with path.open('rb') as f,cab.open('xb') as w:
            f.seek(1312504)
            head=f.read(12)
            size=struct.unpack('<4sII',head)
            require(size==(b'MSCF',0,1758867818),'unexpected WiX cabinet')
            w.write(head)
            left=size[-1]-12
            while left:
                chunk=f.read(min(left,2**22))
                require(chunk,'truncated cabinet')
                w.write(chunk)
                left-=len(chunk)
        def unzip(file,names):
            subprocess.run([seven,'e','-y','-bd','-bso0','-o'+str(stage),str(file),*names],check=True,timeout=300)
        unzip(cab,['a13','a21'])
        for volume in (13,21):
            items=[identifier for v,identifier,digest in LOCK.values() if v==volume]
            unzip(stage/('a'+str(volume)),items)
        for name,(volume,identifier,digest) in LOCK.items():
            require(Path(name).name==name and Path(identifier).name==identifier,'unsafe mapping')
            source=stage/identifier
            verify(source,digest)
            source.rename(dest/name)
    print('WINDOWS_EXTRACT_PASS',len(LOCK),'files',flush=True)
def verify_tools(dest):
    for name,(_,_,digest) in LOCK.items():
        require(hashlib.sha256((dest/name).read_bytes()).hexdigest()==digest,'tool mismatch '+name)
    for tool in ['swift-frontend.exe','clang.exe']:
        subprocess.run([str(dest/tool),'--version'],check=True,timeout=40)
def signer(path,dest):
    verify(path,RC_SHA)
    with zipfile.ZipFile(path) as src:
        exe=src.read(RC+'/rcodesign.exe')
        require(hashlib.sha256(exe).hexdigest()==RC_EXE,'signing tool mismatch')
        (dest/'rcodesign.exe').write_bytes(exe)
        (dest/'COPYING-rcodesign').write_bytes(src.read(RC+'/COPYING'))
    subprocess.run([str(dest/'rcodesign.exe'),'--version'],check=True,timeout=30)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--swift',type=Path,help='local Windows release executable')
    p.add_argument('--rc',type=Path,help='local rcodesign release ZIP')
    p.add_argument('--stdlib',type=Path,help='local Swift.org .pkg with open-source modules')
    p.add_argument('--fetch',action='store_true',help='download missing packages from their original publishers')
    p.add_argument('--cache',type=Path,default=Path('work/downloads'))
    p.add_argument('--dest',type=Path,default=Path('work/bin'))
    p.add_argument('--modules',type=Path,default=Path('work/oss-swift'))
    p.add_argument('--seven',default=shutil.which('7z.exe') or r'C:\Program Files\7-Zip\7z.exe')
    args=p.parse_args()
    require(os.name=='nt','Requires Windows x64')
    dest=args.dest.resolve()
    dest.mkdir(exist_ok=True,parents=True)
    if not list(dest.iterdir()):
        if args.fetch:
            if not args.swift:args.swift=acquire(SWIFT_URL,args.cache,SWIFT_SHA)
            if not args.rc:args.rc=acquire(RC_URL,args.cache,RC_SHA)
        require(args.swift and Path(args.seven).exists(),'provide --swift and have 7-Zip on PATH')
        extract(args.swift,dest,args.seven)
        if args.rc:signer(args.rc,dest)
    verify_tools(dest)
    if (dest/'rcodesign.exe').exists():verify(dest/'rcodesign.exe',RC_EXE)
    if args.fetch and not args.stdlib and not (args.modules/'manifest.json').exists():
        args.stdlib=acquire(STD_URL,args.cache,STD_SHA)
    if args.stdlib or (args.modules/'manifest.json').exists():
        script=Path(__file__).with_name('stdlib.py')
        subprocess.run([sys.executable,str(script),str(args.stdlib or '--check'),str(args.modules)],check=True)
if __name__=='__main__':main()
