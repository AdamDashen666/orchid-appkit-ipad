"""Verify device_report against local test inputs, and optionally real simulator failures."""
import json,sys
from pathlib import Path
from device_report import triage,read
PRIVATE='PRIVATE-test-9471-TEAMID@local.invalid'
cases=[
    ('extension_prefix','Mismatched bundle IDs.'),
    ('extension_prefix','does not have expected identifier prefix'),
    ('platform','no platform and CPU architecture combination'),
    ('signing','0xe8008015'),
    ('signing',{'termination':{'namespace':'CODESIGNING','code':1}}),
    ('watchdog',{'termination':{'namespace':'FRONTBOARD','code':0x8badf00d}}),
    ('selector','unrecognized selector sent to instance'),
    ('symbol',{'termination':{'namespace':'DYLD','reasons':['Symbol not found: '+PRIVATE]}}),
    ('library',{'termination':{'namespace':'DYLD','indicator':'Library not loaded: @rpath/OrcCC.framework/OrcCC'}}),
    ('resource',{'exception':{'type':'EXC_RESOURCE'}}),
    ('crash',{'exception':{'type':'EXC_BAD_ACCESS'}}),
    ('other',{'procName':PRIVATE,'exception':{'type':PRIVATE},'termination':{'namespace':PRIVATE}}),
    ('memory',{'processes':[{'name':'Orchid','reason':'per-process-limit'},{'name':PRIVATE}]}),
    ('other',{'processes':[{'name':'Orchid'},{'name':PRIVATE,'reason':'memory-pressure'}]}),
    ('other',{'processes':[{'name':'Orchid','reason':'vnode-limit'}]}),
    ('other',{'processes':[{'name':'Orchid','reason':'highwater'},{'name':'Pulse','reason':'highwater'}]}),
    ('other',{'termination':[],'processes':{}}),
    ('other',{'exception':{'type':[]},'termination':{'namespace':{}},'procName':42}),
    ('other','App opened'),
    ('platform','Library not loaded, no matching architecture'),
    ('platform','missing compatible arch'),
    ('platform','Library not loaded, incompatible architecture'),
]
def check(test,why):
    if not test:raise ValueError(why)
def test():
    for kind,item in cases:
        text=PRIVATE+'\n'+item if type(item)==str else json.dumps({'app_name':PRIVATE})+'\n'+json.dumps(dict(item,path=PRIVATE))
        result=triage(text)
        check(result['kind']==kind and PRIVATE not in json.dumps(result) and not result['physicalSuccessInferred'],kind)
        if kind=='memory':check(result['process']=='Orchid','process')
        if kind=='library':check(result['mentionedFrameworks']==['OrcCC'],'wrong library')
    print('DEVICE_REPORT_CONTROLS_PASS',len(cases),'synthetic cases')
    for name,kind,why in [('OrchidForge','signing','code signature invalid'),
                          ('OrchidBuild','platform','incompatible architecture'),
                          ('Orchid','library','Library not loaded')]:
        body={'procName':name,'termination':{'namespace':'DYLD','reasons':[why+' '+PRIVATE+'/OrchidPlan.framework/OrchidPlan']}}
        result=triage(json.dumps(body))
        check(result['process']==name and result['kind']==kind and result['mentionedFrameworks']==['OrchidPlan'] and
              PRIVATE not in json.dumps(result) and not result['physicalSuccessInferred'],'service diagnostic')
    print('STUDIO_REPORT_CONTROLS_PASS 3 synthetic cases')
if __name__=='__main__':
    test()
    if len(sys.argv)>1:
        evidence=Path(sys.argv[1])
        check(read(evidence/'Reference/control.stderr')['kind']=='library','missing service mismatch')
        for name in ['Text-macos-15','Text-xcode-27']:
            check(read(evidence/'RichText'/name/'notext.log')['kind']=='symbol','missing text mismatch')
        print('DEVICE_REPORT_SIMULATOR_PASS 3 archived failures')
