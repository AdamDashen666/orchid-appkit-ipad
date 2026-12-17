"""Check in-process IPC and child process observations without assuming iPadOS policy."""
import ast,json,sys,re,hashlib
from pathlib import Path
from verify_loader import write_csv

def require(ok,why):
    if not ok:raise ValueError(why)
def pos(value):return type(value) is int and value>0

def matching_metrics(lines,label,expected):
    records=[s for s in lines.splitlines() if s.startswith(label+' ')]
    if len(records)!=1 or len(records[0])>4096:return False
    body=records[0][len(label)+1:]
    if label=='SIMULATOR_RUNTIME':
        # The log prints the flat simulator profile, then the nested metrics.
        _,separator,rest=body.partition('} {')
        if not separator:return False
        body='{'+rest
    try:result=ast.literal_eval(body)
    except (SyntaxError,ValueError,TypeError,RecursionError):return False
    return json.dumps(result,sort_keys=True)==json.dumps(expected,sort_keys=True)

def inspect(path):
    info=json.loads((path/'process.json').read_bytes())
    code=Path(__file__).with_name('ProcessCheck.m').read_text(encoding='utf8').encode()
    require(info['source']==hashlib.sha256(code).hexdigest(),'wrong source')
    require('iPad Pro' in info['device']['device'] and '(M4)' in info['device']['device'] and
            re.fullmatch(r'\d+\.\d+(\.\d+)?',info['device']['platform']),'wrong simulator')
    require(info['mac']['image']!=info['sim']['image'],'expected distinct binaries')
    rows=[]
    for tag,platform,context in [('mac','MACOS','mac-command'),('sim','IOSSIMULATOR','installed-simulator')]:
        image=info[tag]
        require(re.fullmatch('[a-f0-9]{64}',image['image']) and image['platform']==platform,'invalid image')
        require(image['imports']==['_OBJC_CLASS_$_NSXPCConnection','_OBJC_CLASS_$_NSXPCListener','_posix_spawn','_waitpid'],
                'unexpected imports')
        a=image['metrics']
        require(a['context']==context and type(a['local']) is int and a['local']==42 and pos(a['pid']) and
                pos(image['launchPID']) and image['launchPID']==a['pid'],'wrong caller')
        endpoint=a['endpoint']
        require(endpoint==dict(value=42,server=a['pid'],error=0,timeout=False) and endpoint['timeout'] is False and
                all(type(endpoint[k]) is int for k in ['value','server','error']),
                'no reply from the anonymous in-process listener')
        absent=a['absent']
        w=a['self']
        require(set(absent)=={'spawn'} and pos(absent['spawn']),'negative control accepted')
        if pos(w['spawn']):
            require(set(w)=={'spawn'},'unexplained worker')
            status='rejected'
        else:
            require(type(w['spawn']) is int and w['spawn']==0 and pos(w['child']) and w['child']!=a['pid'],'bad process id')
            require(len(w)==3 and sum(k in w for k in ('exit','signal','waitError','timeout'))==1,'unknown result')
            if 'exit' in w:
                require(type(w['exit']) is int and w['exit']==42,'incorrect worker answer')
                status='returned-42'
            elif 'signal' in w:
                require(pos(w['signal']),'unknown signal')
                status='signal'
            elif 'waitError' in w:
                require(pos(w['waitError']),'invalid wait error')
                status='wait-error'
            else:
                require(w['timeout'] is True,'incorrect timeout')
                status='timed-out'
        if tag=='mac':require(status=='returned-42','missing host control')
        rows.append(dict(xcode=info['xcode'],platform=platform,sdk=image['sdk'],system=info['system'] if tag=='mac' else info['device']['platform'],
            caller=a['pid'],xpcServer=endpoint['server'],xpcReply=endpoint['value'],missing=absent['spawn'],spawn=w['spawn'],
            child=w.get('child',''),outcome=status,exit=w.get('exit',''),signal=w.get('signal',''),sha256=image['image']))
    print('RUNTIME_OBSERVATIONS',info['xcode'],rows[-1]['system'],rows[-1]['outcome'],'simulation only')
    return rows

if __name__=='__main__':
    root=Path(sys.argv[1])
    rows=[]
    for name in ('macos-15','macos-26','xcode-27'):
        folder=root/('Process-'+name)
        lines=(folder/'process.log').read_text(encoding='utf8')
        result=inspect(folder)
        raw=json.loads((folder/'process.json').read_bytes())
        for key,label in [('mac','MAC_RUNTIME'),('sim','SIMULATOR_RUNTIME')]:
            require(matching_metrics(lines,label,raw[key]['metrics']),'runtime transcript differs')
        require('INSTALL_OWN_CONFIRMED org.localtest.orchidruntimetest 1 '+result[-1]['sha256'] in lines and
                lines.count('RUNTIME_OBSERVATIONS ')==1,'incorrect installed image')
        rows+=result
    write_csv(Path(sys.argv[2]),rows)
