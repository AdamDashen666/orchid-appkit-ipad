"""Fetch the pinned LLVM linker for the editor reproduction test, without system installation."""
import argparse,hashlib,os,shutil,subprocess,tempfile
from pathlib import Path
from windows_tools import acquire,verify,require

URL='https://github.com/llvm/llvm-project/releases/download/llvmorg-21.1.6/LLVM-21.1.6-win64.exe'
INSTALLER='11d721f66d46b216f69a4a9db75ac8b36933c50c59da83c67129a06740af22fc'
BINARY='d052a57b431840d022c98516ecb55f1c4ce0540cd8e9b08f9b517de433acf9c9'

def prepare(dest,cache,fetch,seven):
    require(os.name=='nt' and dest.name=='ld64.lld.exe','use the Windows x64 build')
    if not dest.exists():
        require(fetch and seven,'use --fetch with 7-Zip for the first build')
        dest.parent.mkdir(exist_ok=True,parents=True)
        src=acquire(URL,cache,INSTALLER)
        verify(src,INSTALLER)
        obj=subprocess.check_output([seven,'e','-so',src,'bin/ld64.lld.exe'],timeout=300)
        require(len(obj)==68974080 and hashlib.sha256(obj).hexdigest()==BINARY,'unexpected linker')
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            candidate=Path(tmp)/dest.name
            candidate.write_bytes(obj)
            candidate.rename(dest)
    verify(dest,BINARY)
    require(subprocess.check_output([dest,'--version'],timeout=30,text=True).strip()=='LLD 21.1.6','unexpected version')
    print('EDITOR_LINKER_PASS LLD 21.1.6')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dest',type=Path,default=Path('work/llvm-21/ld64.lld.exe'))
    p.add_argument('--cache',type=Path,default=Path('work/downloads'))
    p.add_argument('--fetch',action='store_true')
    p.add_argument('--seven',default=shutil.which('7z.exe') or r'C:\Program Files\7-Zip\7z.exe')
    args=p.parse_args()
    prepare(args.dest.resolve(),args.cache.resolve(),args.fetch,args.seven)
