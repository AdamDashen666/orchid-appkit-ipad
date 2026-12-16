"""Verify results without assuming which bundle fields will affect AppKit."""
from pathlib import Path
import json, re, sys
# name, folder suffix, metadata fields, full bundle signing
SAMPLES=[
    ('Loose',None,'',False),
    ('Tree','folder','',False),
    ('Bare','app','',False),
    ('Executable','app','E',False),
    ('Type','app','ET',False),
    ('Identity','app','EI',False),
    ('Both','app','ETI',False),
    ('Principal','app','ETIP',False),
    ('Complete','app','ETIPV',False),
    ('Signed','app','ETIPV',True),
    ('Folder','folder','ETIPV',False),
    ('Flat','flat','ETIPV',False)
]
def require(value,message):
    if not value:raise ValueError(message)

def verify(data,log=None):
    rows=data['samples']
    require(list(rows)==[item[0] for item in SAMPLES],'unknown trial sequence')
    require('(M4)' in data['simulator']['device'],'wrong simulator')
    for value in (data['launcher'],data['code']):
        require(bool(re.fullmatch('[0-9a-f]{64}',value)),'bad digest')
    for name,suffix,fields,signed in SAMPLES:
        row=rows[name]
        require((row['fields'],row['layout'],row['fullSignature'])==(fields,suffix,signed),'unexpected variant')
        require(row['hash']==row['after'] and (row['hash']==data['launcher'])!=signed,'wrong signature control')
        require(row['code']==data['code'],'changed machine instructions')
        host,inner=row['host'],row['spawn']
        require(host['exit']==0 and inner['exit'] in [0,134],'unexpected status '+name)
        for item,sim in [(host,False),(inner,True)]:
            stages=item['steps']
            complete=['main','shared','launched','visible','finished']
            require(stages and [m['stage'] for m in stages]==complete[:len(stages)],'bad AppKit progression')
            require(len({k['pid'] for k in stages})==1 and all(k['simKey'] is sim and k['system']==data['system'] and k['target']=='Mac' for k in stages),'wrong process')
            require(all(m['visible'] is (m['stage'] in complete[-2:]) for m in stages),'window evidence')
            if item['exit']==0:require(len(stages)==5 and not item['abort'],'incomplete success')
            else:require(item['abort'] and len(stages)<5,'missing signal diagnosis')
        if log is not None:require(log.count('PACKAGE_OBSERVED '+name+' '+str(inner['exit'])+' '+inner['steps'][-1]['stage'])==1,'record/log mismatch')
        first=inner['steps'][0]
        print('PACKAGE_CHECK',name,first['app'],first['identifier'],first['package'],first['principal'],inner['exit'],inner['steps'][-1]['stage'])
    require(rows['Loose']['spawn']['exit']==0 and rows['Complete']['host']['exit']==0,'missing baseline')
    if log is not None:require('PACKAGE_COMPLETE 12' in log,'test ended early')

def check(folder):
    verify(json.loads((folder/'packages.json').read_bytes()),(folder/'packages.log').read_text(encoding='utf-8').splitlines())
if __name__=='__main__':check(Path(sys.argv[1]))
