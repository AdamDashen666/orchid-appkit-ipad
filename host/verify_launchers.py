"""Separate host AppKit stage markers from actual iOS launches."""
from pathlib import Path
import re, json, sys
LAYOUTS=('Loose','Plain','Attached','Main','Archive','Library')
def require(ok,msg):
    if not ok:raise ValueError(msg)
def validate(data,log=None):
    for k in ('launcher','library','archive'):require(bool(re.fullmatch('[0-9a-f]{64}',data[k])),'bad input digest')
    require(set(data['cases'])==set(LAYOUTS),'control cases differ')
    require('(M4)' in data['device']['device'],'wrong simulator profile')
    for key in LAYOUTS:
        case=data['cases'][key]
        host=case['host']
        observation=case['environment']
        observed=observation['control']
        require(case['sha256']==data['launcher']==observation['sha256']==observation['finalSHA256'],'changed image')
        require(case.get('attempts',[0]) in [[0],[124,0]],'unexpected host retries')
        require(case['status']==0 and not observation['timeout'],'host or time limit')
        stages=['main']
        if key in LAYOUTS[:3]:
            stages+=['shared']
            if key=='Attached':stages+=['menuMade','menuSet']
        else:
            if key=='Library':stages+=['library']
            stages+=['applicationMain']
        stages+=['launched','visible','finished']
        def sequence(rows):return [m['stage'] for m in rows]
        require([s for s in sequence(host) if s!='archive']==stages and
                sequence(host).count('archive')==int(key in LAYOUTS[-2:]),'host stages '+key)
        require(sequence(observed)==sequence(host)[:len(observed)] and observed,'invalid comparison state '+key)
        for group,in_sim in [(host,False),(observed,True)]:
            require(len({row['pid'] for row in group})==1 and group[0]['pid']>0,'process mix')
            require(all(row['system']==host[0]['system'] and row['target']=='launcher' and
                        row['simKey'] is in_sim and row['ok'] is True for row in group),'target OS or stage '+key)
        require(('Version '+data['host']+' ') in host[0]['system'] or
            ('Version '+data['host'].removesuffix('.0')+' ') in host[0]['system'],'wrong host system')
        rc=observation['exit']
        reports=observation['reports']
        if rc==0:require(len(observed)==len(host) and not reports,'unverified successful return')
        else:
            require(rc==134 and any('signal 6' in line for line in observation['messages']),'unknown termination')
            for report in reports:
                require(report['pid']==observed[0]['pid'] and report['code']==6 and report['namespace']=='SIGNAL' and
                        'mac/AppKit' in report['frames']['source'],'unknown crash origin')
        marker=f"CONTROL_LAYOUT {key} 0 {rc} {','.join(sequence(observed))} {len(reports)}"
        if log is not None:require(log.count(marker)==1,'marker differs')
        print('CONTROL_VERIFIED',key,data['device']['platform'],rc,sequence(observed),[r['frames']['api'] for r in reports])
    if log is not None:require(log.count('CONTROL_COMPLETE 6')==1,'incomplete layout run')

def check(folder):
    validate(json.loads((folder/'comparison.json').read_bytes()),(folder/'controls.log').read_text(encoding='utf-8').splitlines())
if __name__=='__main__':check(Path(sys.argv[1]))
