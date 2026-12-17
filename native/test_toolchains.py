"""Negative controls for platform, tool metadata and signed output differences."""
from compare_toolchains import compare,checked,require,HASHES
from pathlib import Path
import sys

def test(folder):
    count=0
    def rejected(a,b,target):
        nonlocal count
        try:compare(a,b,target)
        except (ValueError,IndexError,KeyError):
            count+=1
            return
        raise ValueError('accepted a changed or mislabeled build')
    for kind in ['device','sim']:
        for name in HASHES:
            bundle=folder/(kind+'-'+name)
            for style in ['driver','cc1']:
                a,b=((bundle/f'{style}-{v}.bin').read_bytes() for v in [21,23])
                require(compare(a,b,kind) in [41,42],'unexpected byte difference')
                rejected(b,a,kind)
                rejected(a,a,kind)
                rejected(a,b,'device' if kind=='sim' else 'sim')
                rejected(a,(bundle/(('driver' if style=='cc1' else 'cc1')+'-23.bin')).read_bytes(),kind)
                u,v,h=checked(a,kind,'21')
                for offset in (u,v,h,h+45,8192,len(a)-1):
                    changed=bytearray(a)
                    changed[offset]^=1
                    rejected(bytes(changed),b,kind)
    require(count==120,'missing control')
    print('LINKER_CONTROLS_PASS',count)
if __name__=='__main__':test(Path(sys.argv[1]))
