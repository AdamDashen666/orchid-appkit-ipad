"""Validate independently built archives against pre-recorded Orchid 0.15.2 exports.
Input archives are read only. No Mac or editor binaries are required on Windows.
"""
from pathlib import Path
import argparse,hashlib,json
from check_export import check_export,require

HASHES={
    'OrchardSwift':('Orchard-01','33f476be4da872476e2a716cc034012ed88ff6d53679477aa2ffc4c7d6d6f67c',
                    '23d1765f5cfbf17c2241dd537a1403401cf901aeeaff08e2788a20e0d8e3fc21'),
    'Updated':('Orchard-03','f879c38d456572a89014c3cf244111c2c8dbe84009a41fd48baffcddbab1cbf2',
               '0c8019ca1f16fa986834eb8f5d7a6d4808e1fbee6a772c93332f7bdd4b6908d5'),
    'PulseSwift':('Pulse-01','226f9d620623bb6669719edde832f96a97e05ef7a1184eb7df6e27b2bf5d718b',
                  'a68bafed7a6afad8aa31b720f3db890564e388a626e39b1a7c536a81cfa3b68f')
}
def check(folder,editors=()):
    for sim,target in enumerate(('device','sim')):
        base=folder/target
        index=json.loads((base/'build.json').read_bytes())
        for name,record in HASHES.items():
            entry,=[item for item in index if item['case']==name]
            archive=base/(name+('.sim.zip' if sim else '-lld.ipa'))
            raw=archive.read_bytes()
            require(hashlib.sha256(raw).hexdigest()==record[sim+1]==entry['raw'],'archive differs from editor')
            require(check_export(archive,bool(sim),record[0].split('-')[0])==entry['text'],'code record mismatch')
            for editor in editors:
                copy=editor/(record[0]+('.sim.zip' if sim else '.ipa'))
                require(raw==copy.read_bytes(),'reference bytes differ')
            print('WINDOWS_EDITOR_RAW_PASS',target,name,len(raw),record[sim+1])
    print('WINDOWS_EDITOR_MATCH 6')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('editors',nargs='*',type=Path)
    a=p.parse_args()
    check(a.folder,a.editors)
