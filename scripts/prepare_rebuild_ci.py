"""Stage the released source and two pinned inputs on a clean hosted Mac for the local build recipe."""
from pathlib import Path
import os,re,subprocess,shutil,plistlib,zipfile
from verify_studio_delivery import require,digest
from restore_build import restore

def main():
    require(os.getenv('RUNNER_ENVIRONMENT')=='github-hosted' and os.uname().machine=='arm64','hosted ARM Mac only')
    root=Path('work/test-dist').resolve()
    source=root/'Source'
    known=root/'Evidence/Editor'
    for key in ('EDITOR_RUN','PLAN_RUN','ENGINE_RUN'):
        require(re.fullmatch('[0-9]+',os.environ[key]),'bad run id')
    require(os.environ['IPA_SHA']==digest(known/'Orchid-resign.ipa'),'different editor')
    with zipfile.ZipFile(known/'Orchid-resign.ipa') as archive:
        info=plistlib.loads(archive.read('Payload/Orchid.app/Info.plist'))
        expected=('0.15.3','27') if os.environ.get('ORCHID_0153')=='1' else ('0.15.2','26')
        require((info['CFBundleShortVersionString'],info['CFBundleVersion'])==expected,
                'mismatched original and rebuild configuration')
    require((known/'service-source.txt').read_text().split()==[os.environ['PLAN_RUN'],os.environ['PLAN_SHA']] and
            (known/'engine-source.txt').read_text().split()==[os.environ['ENGINE_RUN'],os.environ['ENGINE_SHA']],'unexpected provenance')
    (root/'IPA').mkdir()
    (root/'Inputs').mkdir()
    for original,dest in [(known/'Orchid-resign.ipa','IPA'),(Path('work/service/studio.tar.gz'),'Inputs'),
                         (Path('work/engine/source-engine.zip'),'Inputs')]:
        shutil.copyfile(original,root/dest/original.name)
    source.mkdir()
    subprocess.run(['git','checkout-index','-a','--prefix='+str(source)+'/'],check=True)
    files=sorted(p for p in root.rglob('*') if p.is_file())
    (root/'SHA256SUMS.txt').write_text(''.join(digest(p)+'  '+p.relative_to(root).as_posix()+'\n' for p in files),encoding='utf8')
    restore(root,Path('work/rebuilt'))

if __name__=='__main__':main()
