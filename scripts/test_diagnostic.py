"""Mutate app-owned controls only in disposable test archives. Never sign or install them."""
from pathlib import Path
from compare_signing import snapshot, compare
from check_ipa import require
from test_signing import denied
import sys,zipfile,tempfile,copy

def test(path):
    original=snapshot(path)
    require([e['info']['CFBundleExecutable'] for e in original]==['OrchidCheck','OrchidOne','OrchidTwo'],'wrong fixture')
    denied(lambda:snapshot(path,True),'must be personally signed')
    denied(lambda:compare(original,original[:2]),'changed number of frameworks')
    denied(lambda:compare(original,(original[0],original[2],original[1])),'mismatch: text')
    with tempfile.TemporaryDirectory() as tmp,zipfile.ZipFile(path) as src:
        for key in ['OrchidOne','OrchidTwo','OrchidCheck']:
            p='Payload/OrchidCheck.app/'+('Frameworks/'+key+'.framework/' if key!='OrchidCheck' else '')+key
            require(p in src.namelist(),'missing diagnostic image')
            target=Path(tmp)/(key+'.zip')
            with zipfile.ZipFile(target,'w') as dest:
                for m in src.infolist():
                    data=bytearray(src.read(m))
                    if m.filename==p:
                        require(len(data)>8192,'small test fixture')
                        data[8192]^=1
                    dest.writestr(copy.copy(m),data)
            try:snapshot(target)
            except ValueError as e:
                require('hash mismatch' in str(e) or 'resource integrity mismatch' in str(e),'incorrect corruption reason')
            else:raise ValueError('changed image accepted')
        p=Path(tmp)/'missing.zip'
        with zipfile.ZipFile(p,'w') as out:
            for m in src.infolist():
                if '/OrchidTwo.framework/' not in m.filename:out.writestr(copy.copy(m),src.read(m))
        denied(lambda:snapshot(p),'unexpected framework list')
    print('DIAGNOSTIC_SIGNATURE_NEGATIVES_PASS',7)
if __name__=='__main__':test(Path(sys.argv[1]))
