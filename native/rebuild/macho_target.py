"""Select the upstream LLVM Mach-O target compatibility logic in our pinned open-source build.
See XTool mobile, a75d464, scripts/repair-mobile-compiler-linker.sh. No Apple code is patched.
Only the transient build tree is edited. Keep the unmodified downloaded archive and its checksum.
"""
from pathlib import Path
import hashlib, json, sys

BEFORE='39a6e8d7ecf0a658bdb8ef39cf3a872b3e8b7c38a8be3d398864bff5323e2d99'
AFTER='02abb70d60fb149ee746052c8540d313b1fd9b95ce7956fef323194b422a9621'
DELTA='0656379d6592f14f85d956be507720c4621fecbda570f061ece1b1a61b64786c'

def digest(b):return hashlib.sha256(b).hexdigest()
def compatible(b):
    if digest(b)==AFTER:return b
    if digest(b)!=BEFORE:raise ValueError('unexpected LLVM MachO input source')
    start=b.index(b'  // Swift LLVM fork downstream change start',b.index(b'static bool checkCompatibility('))
    end=b.index(b'  auto it = find_if(platformInfos',start)
    if digest(b[start:end])!=DELTA:raise ValueError('unexpected downstream implementation')
    out=b[:start]+b[end:]
    if digest(out)!=AFTER or b'which is different from target platform' not in out or b'it->target.MinDeployment >' not in out:
        raise ValueError('unexpected compatibility check')
    return out

def main(src):
    if (src/'.orchid-rev').read_text().strip()!='4e6cdf5caf79efbe1fab78387437ad6372c4b8df':
        raise ValueError('unrecognized LLVM revision')
    path=src/'lld/MachO/InputFiles.cpp'
    raw=path.read_bytes()
    out=compatible(raw)
    if raw!=out:path.write_bytes(out)
    record={'originalSHA256':BEFORE,'outputSHA256':digest(path.read_bytes()),'downstreamDifference':DELTA,
            'revision':(src/'.orchid-rev').read_text().strip(),'path':'lld/MachO/InputFiles.cpp'}
    Path('out/lld-target.json').write_text(json.dumps(record,indent=2)+'\n')
    print('LLVM_MACHO_TARGET_LOGIC',record)
if __name__=='__main__':main(Path(sys.argv[1]))
