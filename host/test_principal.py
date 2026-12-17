"""Negative controls for identification of the macOS principal class and its image list."""
from pathlib import Path
from copy import deepcopy
import json,sys
import verify_principal as report

def rejected(f):
    try:f()
    except (ValueError,TypeError,KeyError,IndexError,AttributeError):return
    raise AssertionError('a corrupted control was accepted')

def run(folder):
    source=report.read(folder/'principal.json')
    count=0
    for label,data in [('control',source['control']),*[('paired',r['paired']) for r in source['entries'].values()]]:
        result=report.trace(data,set(),label=='control')
        assert result['opened']
        for n in range(22):
            doc=deepcopy(data)
            a,b,c=doc['states']
            pids=set()
            if n==0:doc['exit']=1
            elif n==1:doc['client']='not-a-digest'
            elif n==2:doc['states'].reverse()
            elif n==3:pids.add(a['pid'])
            elif n==4:b['pid']+=10
            elif n==5:b['accepted']=1
            elif n==6:a['appkit']=False
            elif n==7:a['chain']=c['chain']
            elif n==8:b['images']=list(c['images'])
            elif n==9:c['images'].append(c['images'][0])
            elif n==10:c['opened']=False
            elif n==11:c['address']=1
            elif n==12:c['sameImage']=False
            elif n==13:c['sameClass']=False
            elif n==14:c['cause']='platform'
            elif n==15:c['dependency']='Missing'
            elif n==16:c['chain'][0]['class']='NotThePrincipal'
            elif n==17:c['chain'][1]['class']='NSObject'
            elif n==18:c['chain'][0]['image']='UnknownImage'
            elif n==19:c['chain'].pop()
            elif n==20:c['images'].remove(c['chain'][0]['image'])
            elif n==21:doc['states'].pop()
            rejected(lambda:report.trace(doc,pids,label=='control'))
            count+=1
    return count

if __name__=='__main__':
    folder=Path(sys.argv[1])
    checks=sum(run(item) for item in sorted(folder.glob('Principal-*')))
    if (folder/'Additional-xcode-27').is_dir():checks+=run(folder/'Additional-xcode-27')
    print('PRINCIPAL_NEGATIVE_CONTROLS_PASS',checks)
