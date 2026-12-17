"""Reject mismatched launcher, timestamps, process records, source markers and entry metadata."""
from copy import deepcopy
from pathlib import Path
import sys
from verify_usage import check,read,compare,MAIN,IDE

def controls(folder,evidence):
    sample=read(folder/'activity.json')
    project=read(folder/'ide.json')
    lines=(folder/'session.log').read_text(encoding='utf8').splitlines()
    compare(sample,project,lines,evidence)
    tests=0
    def reject(data=sample,ide=project,log=lines):
        nonlocal tests
        try:compare(data,ide,log,evidence)
        except (AssertionError,ValueError,KeyError,TypeError,IndexError,AttributeError):
            tests+=1
        else:raise ValueError('accepted malformed control '+str(tests))
    reject(dict(sample,pid=False))
    reject(dict(sample,version='27.2'))
    reject(dict(sample,frames=sample['frames'][:-1]))
    reject(dict(sample,tools=sample['tools'][1:]))
    reject(dict(sample,originals=sample['originals'][::-1]))
    reject(ide=dict(project,samples=[]))
    for i,frame in enumerate(sample['frames']):
        for field,value in [('pid',frame['pid']+1),('second',frame['second']+1),('stage','build' if i<3 else 'source'),
                            ('images',frame['images']+[IDE]),('images',[f for f in frame['images'] if f!=MAIN]),
                            ('images',[f for f in frame['images'] if f!=IDE])]:
            data=deepcopy(sample)
            data['frames'][i][field]=value
            reject(data)
        reject(log=[x for x in lines if not x.startswith('ACTIVITY_FRAME '+frame['stage']+' ')])
    for name in (MAIN,IDE):
        for field,value in [('sha','0'*64),('filetype',True),('arch','x86_64'),('commands',0),('header','invalid'),
                            ('platforms',[False]),('appkit',['_Fake','_Fake']),('appkit',['../outside'])]:
            data=deepcopy(sample)
            data['entries'][name][field]=value
            reject(data)
    for row in [[0,1,MAIN],[sample['pid'],1,IDE],[1,1,MAIN],[3,2,'../unrelated']]:
        data=deepcopy(sample)
        data['tools'][-1]['selected'].append(row)
        reject(data)
    print('GUI_ACTIVITY_NEGATIVES_PASS',tests)
if __name__=='__main__':controls(*map(Path,sys.argv[1:]))
