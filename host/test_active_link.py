"""Negative controls for the GUI-session-to-linker association. Local copies only."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json,sys
from pathlib import Path
from active_link import check,observed,validate_files
from verify_active_link import compare

def test(evidence):
    base=evidence/'Active'
    active=base/'Control-xcode-27/activity.json'
    before=json.loads((evidence/'Bindings/bindings.json').read_bytes())
    folder=base/'Bindings'
    after=json.loads((folder/'bindings.json').read_bytes())
    result=compare(active,before,after)
    check(len(result)==1027,'wrong coverage')
    count=0
    def reject(testcase):
        nonlocal count
        try:
            with redirect_stdout(StringIO()):testcase()
        except ValueError:count+=1;return
        raise AssertionError('inconsistent observation accepted')
    def changed(s):return '0'*len(s) if set(s)!={'0'} else '1'*len(s)
    def alter(d,keys,replacement):
        for key in keys[:-1]:d=d[key]
        d[keys[-1]]=replacement
    for field,value in [('run',before['run']),('version','27.2'),('activity',{}),('sdk',{}),('imports',{}),
            ('launcher',[]),('before',[]),('names',before['names'])]:
        copy=deepcopy(after)
        copy[field]=value
        reject(lambda:compare(active,before,copy))
    for target in ('iphoneos','iphonesimulator'):
        copy=deepcopy(after)
        copy['packages'][target]['build']='26'
        reject(lambda:compare(active,before,copy))
        for kind in ('system','editor'):
            for mode in ('bound','unresolved'):
                key=before['results'][target][kind][mode][0]
                copy=deepcopy(after)
                copy['results'][target][kind][mode].remove(key)
                reject(lambda:compare(active,before,copy))
    for name in sorted(before['panel']['observed'])[::15]:
        copy=deepcopy(after)
        copy['panel']['observed'][name]='Changed'
        reject(lambda:compare(active,before,copy))
    copy=deepcopy(after)
    copy['panel']['observed']['_UnknownSymbol']='Untrusted'
    reject(lambda:compare(active,before,copy))
    reject(lambda:observed(base/'counts.json'))
    data=json.loads((folder/'read.json').read_bytes())
    class File:
        def __init__(self,d):self.d=d
        def __truediv__(self,key):return self if key=='read.json' else folder/key
        def read_bytes(self):return json.dumps(self.d).encode()
    for fields,v in [(['reference'],changed(data['reference'])),(['originals','27.3','after'],'1'*64),
                (['observations'],data['observations'][:-1])]:
        copy=deepcopy(data)
        alter(copy,fields,v)
        reject(lambda:validate_files(File(copy),active))
    for i in range(3,len(data['observations'])):
        for key in ['opened','principal']:
            copy=deepcopy(data)
            copy['observations'][i]['after'][key]=True
            reject(lambda:validate_files(File(copy),active))
        copy=deepcopy(data)
        section=copy['observations'][i]
        section['final']=section['sha']=changed(section['sha'])
        reject(lambda:validate_files(File(copy),active))
    print('GUI_LINK_NEGATIVES_PASS',count)
if __name__=='__main__':test(Path(sys.argv[1]))
