"""Apply corruptions to copies of the measurements in a temporary directory."""
from pathlib import Path
from copy import deepcopy
import json,sys,tempfile
import verify_process as proc
import verify_provider as provider

def read(path):return json.loads(path.read_bytes())

def reject(run):
    try:run()
    except (ValueError,TypeError,KeyError,SyntaxError):return
    raise AssertionError('corrupted observation accepted')

def cases(evidence):
    result=0
    with tempfile.TemporaryDirectory() as t:
        folder=Path(t)
        for platform in ('macos-15','macos-26','xcode-27'):
            source=evidence/'Providers'/('Provider-'+platform)
            current=read(source/'provider.json')
            dest=folder/'provider.json'
            log=(source/'provider.log').read_bytes()
            (folder/'provider.log').write_bytes(log)
            def inspect():provider.inspect(folder,evidence/'Xcode')
            dest.write_text(json.dumps(current))
            inspect()
            for version in provider.TARGETS[platform]:
                for idx in range(14):
                    d=deepcopy(current)
                    r=d['records'][version]
                    c=r['paired']['check']
                    if idx==0:r['checkStatus']=True
                    elif idx==1:r['strongCount']=0
                    elif idx==2:r['before'][0]='a'*64
                    elif idx==3:r['after'][1]='b'*64
                    elif idx==4:r['roots'].reverse()
                    elif idx==5:c['pid']=d['control']['check']['pid']
                    elif idx==6:c['negative']=True
                    elif idx==7:c['opened']=int(c['opened'])
                    elif idx==8:c['name']='TestControl'
                    elif idx==9:c['dependency']='../other/image'
                    elif idx==10:r['mac']['status']=False
                    elif idx==11:r['slices'][1]=['x86_64']
                    elif idx==12:r['mac']['check']['pid']+=100000
                    elif idx==13:d['control']['check']['resolved']=False
                    dest.write_text(json.dumps(d))
                    reject(inspect)
                    result+=1
            dest.write_text(json.dumps(current))
            (folder/'provider.log').write_bytes(log+log)
            reject(inspect)
            result+=1
            source=evidence/'Processes'/('Process-'+platform)
            data=read(source/'process.json')
            lines=(source/'process.log').read_text(encoding='utf8')
            test=folder/'process.json'
            test.write_text(json.dumps(data))
            proc.inspect(folder)
            for key,label in [('mac','MAC_RUNTIME'),('sim','SIMULATOR_RUNTIME')]:
                original=data[key]['metrics']
                if not proc.matching_metrics(lines,label,original):raise ValueError('missing matching log')
                for bad in ('',lines+lines,lines.replace(label,'REMOVED')):
                    if proc.matching_metrics(bad,label,original):raise AssertionError('incomplete transcript accepted')
                    result+=1
                for idx in range(18):
                    d=deepcopy(data)
                    part=d[key]
                    a=part['metrics']
                    if idx==0:d['source']='0'*64
                    elif idx==1:part['image']='broken'
                    elif idx==2:d['mac']['image']=d['sim']['image']
                    elif idx==3:part['platform']='IOS'
                    elif idx==4:part['imports'].pop()
                    elif idx==5:part['launchPID']+=1
                    elif idx==6:a['context']='device'
                    elif idx==7:a['endpoint']['value']=42.0
                    elif idx==8:a['endpoint']['error']=False
                    elif idx==9:a['endpoint']['server']+=1
                    elif idx==10:a['endpoint']['timeout']=0
                    elif idx==11:a['absent']['spawn']=0
                    elif idx==12:a['self']=dict(spawn=0,child=a['pid'],exit=42)
                    elif idx==13:a['self']=dict(spawn=0,child=99999,exit=0)
                    elif idx==14:a['self']=dict(spawn=1,exit=42)
                    elif idx==15:a['self']=dict(spawn=0,child=99999,exit=42,signal=1)
                    elif idx==16:a['local']=42.0
                    elif idx==17:d['device']['device']='iPhone'
                    test.write_text(json.dumps(d))
                    reject(lambda:proc.inspect(folder))
                    result+=1
    print('RUNTIME_RECORD_NEGATIVES_PASS',result)

if __name__=='__main__':cases(Path(sys.argv[1]))
