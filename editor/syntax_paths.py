"""Keep Swift 5 #file strings stable using a read-only compiler VFS overlay.
This never creates or modifies real directories under the virtual prefix.
"""
from pathlib import Path
import json,sys

BASE='/Users/runner/work/orchid-appkit-ipad/orchid-appkit-ipad/work/swift-syntax/Sources'
def collect(src):
    src=src.resolve(strict=True)
    files=[]
    for f in sorted(src.rglob('*.swift')):
        if any(part.endswith('.docc') for part in f.parts):continue
        if f.is_symlink() or src not in f.resolve().parents or not f.is_file():raise ValueError('invalid Swift source')
        name=BASE+'/'+f.relative_to(src).as_posix()
        files.append({'name':name,'type':'file','external-contents':f.as_posix()})
    if not files:raise ValueError('expected a SwiftSyntax checkout')
    return dict(version=0,roots=files,**{'use-external-names':False})

def rewrite(overlay,items):
    lookup={rec['external-contents']:rec['name'] for rec in overlay['roots']}
    original=items.read_text(encoding='utf8').splitlines()
    results=[lookup[Path(p).resolve(strict=True).as_posix()] for p in original]
    if not results or len(set(results))!=len(results):raise ValueError('missing or repeated inputs')
    items.write_text('\n'.join(results)+'\n',encoding='utf8',newline='\n')

if __name__=='__main__':
    src,output,*files=map(Path,sys.argv[1:])
    if not files:
        content=collect(src)
        output.write_text(json.dumps(content,sort_keys=True),encoding='utf8')
        print('VIRTUAL_SWIFT_FILES',len(content['roots']))
    else:
        contents=json.loads(output.read_bytes())
        for file in files:rewrite(contents,file)
