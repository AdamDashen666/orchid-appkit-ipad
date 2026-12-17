"""Make a separate source tree with the two verified build inputs, without credentials or CI artifacts.
Only creates a new directory. Does not compile or install anything.
"""
from pathlib import Path
import argparse,shutil
from verify_inputs import verify
from verify_studio_delivery import verify_manifest,digest,require

def restore(root,dest):
    root=root.resolve()
    dest=dest.resolve()
    require(not dest.exists() and dest.parent.is_dir() and root not in dest.parents,'use a fresh directory outside the distribution')
    verify_manifest(root)
    verify(root)
    source=root/'Source'
    info=root/'Evidence/Editor'
    shutil.copytree(source,dest)
    for original in source.rglob('*'):
        if original.is_file():
            require(digest(original)==digest(dest/original.relative_to(source)),'source copy changed')
    def place(original,rel):
        new=dest/rel
        require(not new.exists() and dest in new.resolve().parents,'unexpected destination')
        new.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(original,new)
        require(digest(original)==digest(new),'input copy changed')
    place(root/'Inputs/source-engine.zip','work/from-source/source-engine.zip')
    place(root/'Inputs/studio.tar.gz','work/studio-input/studio.tar.gz')
    for key in ('studio.json','Package.resolved','host.txt','studio.log','device-OrchidPlan.txt','sim-OrchidPlan.txt'):
        place(info/('service-'+key),'work/studio-input/'+key)
    place(info/'service-source.txt','work/service-source.txt')
    place(info/'engine-source.txt','out/engine-source.txt')
    print('PREPARED_BUILD_TREE',dest)
    print('Use an Apple Silicon Mac with Xcode for the next step: bash editor/local-build.sh')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dest',type=Path)
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[2])
    restore(**vars(parser.parse_args()))
