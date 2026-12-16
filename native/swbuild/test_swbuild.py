"""Mutate verified simulator reports locally. Does not synthesize a successful device run."""
from pathlib import Path
import json,sys,tempfile
from verify_swbuild import verify_report

def test(report):
    good=verify_report(report,True)
    edits=[]
    for field,value in [('environment','device'),('platform',2),('attempt',True),('attempt',1),('passed',1),
                        ('passed',False),('system','17.6'),('system',None),('schema',True),('schema',2),
                        ('serial','not-a-device'),('recorded',{}),('recorded',[])]:
        edits.append(dict(good,**{field:value}))
    rows=good['recorded']
    for i,line in enumerate(rows):
        edits.append(dict(good,recorded=rows[:i]+rows[i+1:]))
        edits.append(dict(good,recorded=rows[:i]+[line,line]+rows[i+1:]))
    for source,new in [('SWB_CLOSURE','SWB_CLOSURE sim T1,T3,T3'),
                       ('SWB_REGISTRY','SWB_REGISTRY sim macosx macosx26.5'),
                       ('SWB_LIVE','SWB_LIVE device 0'),
                       ('SWB_COMPLETED aggregate','SWB_COMPLETED aggregate failed')]:
        copy_=rows[:]
        index,=[i for i,v in enumerate(copy_) if v.startswith(source)]
        copy_[index]=new
        edits.append(dict(good,recorded=copy_))
    edits.extend(dict(good,recorded=v) for v in [rows[::-1],rows+['/temporary/private'],
        rows+['SWB_FAILURE sim'],rows[:-1]+['a'*270],rows[:-1]+[None]])
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)/'bad.json'
        cases=[(json.dumps(x),True) for x in edits]
        cases.extend([(json.dumps(good),False),(json.dumps(dict(good,environment='device',platform=2)),False),
            ('{"attempt":2,'+json.dumps(good)[1:],True),(' '*65537,True)])
        for s,sim in cases:
            path.write_text(s,encoding='utf8')
            try:verify_report(path,sim)
            except ValueError:continue
            raise ValueError('accepted an invalid simulator report')
    print('SWBUILD_NEGATIVES_PASS',len(cases),'simulator evidence cannot verify a physical device')
if __name__=='__main__':test(Path(sys.argv[1]))
