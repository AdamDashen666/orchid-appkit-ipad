"""Reject malformed runtime reports without touching real app data or a signing identity."""
from pathlib import Path
import copy,sys
from verify_components import verify,load,PARTS,require,device_reference
def tests(expected):
    trials=[]
    for k in PARTS:
        for key,val in [('text','0'*64),('ready',False),('ready',1),('unexpected',None)]:
            def alter(d,k=k,key=key,val=val):d['components'][k][key]=val
            trials.append(alter)
        trials.append(lambda d,k=k:d['components'].pop(k))
    for key,val in [('schema',True),('schema',2),('build','9999'),('target','unknown'),('extra','ignored')]:
        trials.append(lambda d,key=key,val=val:d.update({key:val}))
    for key,val in [('count',131),('count',132.0),('digest','0'*64)]:
        trials.append(lambda d,key=key,val=val:d['specs'].update({key:val}))
    for n,mutate in enumerate(trials):
        copy_report=copy.deepcopy(expected)
        mutate(copy_report)
        try:verify(copy_report,expected)
        except (TypeError,ValueError,KeyError):continue
        raise AssertionError('missed trial '+str(n))
    print('COMPONENT_NEGATIVES_PASS',len(trials))
if __name__=='__main__':
    folder=Path(sys.argv[1])
    tests(load(folder/'component-reference.json')['report'])
    if (folder/'Orchid-resign.ipa').exists():tests(device_reference(folder/'Orchid-resign.ipa')[0])
