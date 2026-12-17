"""Compare source snapshots to a self-contained public Git bundle. No network or worktree checkout."""
from pathlib import Path
import hashlib,json,re,subprocess,sys,tempfile,zipfile

def require(ok,why):
    if not ok:raise ValueError(why)
def files(repo,commit):
    require(re.fullmatch('[0-9a-f]{40}',commit),'expected a full commit ID')
    raw=subprocess.check_output(['git','-C',repo,'ls-tree','-rz',commit])
    mapping={}
    for line in raw.split(b'\0'):
        if not line:continue
        info,name=line.decode('utf8').split('\t',1)
        mode,kind,oid=info.split()
        require(mode in ('100644','100755') and kind=='blob' and name not in mapping,'unexpected Git tree entry')
        mapping[name]=oid
    return mapping
def blob(b):
    return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def verify(repo,root):
    metadata=json.loads((root/'Evidence/CI/source.json').read_bytes())
    book=json.loads((root/'Evidence/CI/primary.json').read_bytes())
    current=metadata['current']
    release=metadata['release']
    original,=[p['commit']for p in book['items'] if p['path']=='IPA/Orchid-resign.ipa']
    require(release==original and current!=original,'wrong release commit')
    stored=files(repo,current)
    snapshots={'0.15.2':release}
    for item in book['items']:
        if item['path']=='Update/Orchid-0.15.3-resign.ipa':snapshots['0.15.3']=item['commit']
    tip=subprocess.check_output(['git','-C',repo,'rev-parse','refs/heads/main']).decode().strip()
    require(tip==current,'incorrect branch tip')
    upstream='0419e39b751513b4818041a3010122cd4f66784f'
    for commit in (current,*snapshots.values()):
        tree=subprocess.check_output(['git','-C',repo,'rev-parse',commit+':reference']).decode().strip()
        require(tree==upstream and metadata['referenceTree']==tree,'different upstream snapshot')
    for sha in sorted({release}|{i['commit'] for i in book['items']}):
        require(re.fullmatch(r'[0-9a-f]{40}',sha),'bad original reference')
        subprocess.run(['git','-C',repo,'merge-base','--is-ancestor',sha,current],check=True)
    folder=root/'Source'
    visible={p.relative_to(folder).as_posix():blob(p.read_bytes()) for p in folder.rglob('*') if p.is_file()}
    require(visible==stored,'current source differs from Git blobs')
    for version,commit in snapshots.items():
        first=files(repo,commit)
        with zipfile.ZipFile(root/('Inputs/Editor-'+version+'-Source.zip')) as z:
            names=[p.filename for p in z.infolist() if not p.is_dir()]
            require(z.comment==commit.encode() and len(names)==len(first) and set(names)=={'Source/'+key for key in first},
                    'wrong archival source tree')
            require(all(blob(z.read('Source/'+key))==v for key,v in first.items()),'released source differs from Git blobs')
        print('ARCHIVAL_SOURCE_PASS',version,len(first),commit)
    print('PUBLIC_GIT_SOURCE_PASS',len(stored),current)
def main(root):
    bundle=root/'Source-history.bundle'
    with tempfile.TemporaryDirectory(prefix='Orchid-source-') as t:
        repo=Path(t)/'history.git'
        subprocess.run(['git','-c','protocol.allow=never','-c','protocol.file.allow=always',
                        'clone','-q','--bare','--branch','main',bundle,repo],check=True)
        subprocess.run(['git','-C',repo,'fsck','--full','--no-dangling'],check=True)
        verify(repo,root)
if __name__=='__main__':main(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parents[2])
