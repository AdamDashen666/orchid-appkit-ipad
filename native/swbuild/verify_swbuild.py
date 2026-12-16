"""Replay Swift Build scope, platform, project, service and plan evidence offline.
Device targets can only be accepted as built. A self-report is not device attestation.
"""
from pathlib import Path
import hashlib, json, re, sys, zipfile, argparse
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
from check_ipa import require
from compare_signing import snapshot

REV='a7e946cbf4ce7f11b21f748d20402eb81e61f962'
PINS='af3e9b73061bc4b9abb3d4be4a53025b2fb2c07f4b80a12d878e0f6890214977'
def digest(data):return hashlib.sha256(data).hexdigest()
def ordered(lines,patterns):
    position=-1
    for pattern in patterns:
        next_=[i for i,row in enumerate(lines) if re.fullmatch(pattern,row)]
        require(len(next_)==1 and next_[0]>position,'missing, duplicate or reordered marker '+pattern)
        position=next_[0]

def verify_plan(lines,tag,report=False,client=False):
    if client:
        # Errors are required on the intentionally broken input only.
        a,b=lines.index('SWB_CLIENT_BEGIN invalid'),lines.index('SWB_CLIENT_BEGIN recover')
        require(a<b and 'SWB_CLIENT_ERROR Model bad-input' in lines[a:b],'missing invalid input control')
        require([line for line in lines if line.startswith('SWB_CLIENT_BEGIN ')]==
           ['SWB_CLIENT_BEGIN '+s for s in ('description','aggregate','unchanged','changed','invalid','recover')],'unexpected incremental sequence')
        expected={'description':[],'aggregate':['Model 6 42','Views 42 54','Orchard 54 57'],'unchanged':[],
                  'changed':['Model 8 56','Views 56 68','Orchard 68 71'],'invalid':[],
                  'recover':['Model 11 77','Views 77 89','Orchard 89 92']}
        for name,tasks in expected.items():
            start=lines.index('SWB_CLIENT_BEGIN '+name)
            end=next((i for i in range(start+1,len(lines)) if lines[i].startswith('SWB_CLIENT_BEGIN ')),len(lines))
            events=lines[start:end]
            actual=[line.split(' ',1)[1] for line in events if line.startswith('SWB_CLIENT_TASK ')]
            require(actual==tasks,'incorrect incremental work '+name+' '+repr(actual))
            result='failed' if name=='invalid' else 'succeeded'
            ordered(events,[rf'SWB_OP {tag} {name} {result} events=[1-9][0-9]* tasks=[0-9]+'])
        ordered(lines,['SWB_CLIENT_RESULT aggregate 57','SWB_CLIENT_RESULT unchanged 57','SWB_CLIENT_RESULT changed 71',
                  'SWB_EXPECTED_REJECTION bad-input','SWB_CLIENT_RESULT recover 92'])
        lines=lines[:a]+[line for line in lines[a:b] if not line.startswith('SWB_BUILD_DIAGNOSTIC error')]+lines[b:]
    require(not any(re.match(r'SWB_(FAILURE|(?:SESSION|BUILD)_DIAGNOSTIC error)',x) for x in lines),'reported build failed')
    patterns=[f'SWB_PIF_READY {tag} 12 1 4',f'SWB_LIVE {tag} 0',f'SWB_SESSION_OPEN {tag} 1']
    if tag!='mac':patterns.append(rf'SWB_TOOLCHAIN {tag} org\.localtest\.orchid\.aggregate metadata-only')
    patterns.extend([f'SWB_PIF_ACCEPTED {tag}',f'SWB_WORKSPACE {tag} T1=Model,T2=Views,T3=Orchard,T4=Unused',
                     f'SWB_CLOSURE {tag} T[123],T[123],T[123]',f'SWB_SETTING {tag} TARGET_NAME=Orchard',
                     ])
    if tag!='mac':patterns.append(rf'SWB_REGISTRY {tag} orchid orchid1\.0')
    for mode in ['description','aggregate']:
        patterns.extend([rf'SWB_DESCRIPTION {tag} {mode} [a-f0-9]{{32}}',f'SWB_COMPLETED {mode} ok',
                         rf'SWB_OP {tag} {mode} succeeded events=[1-9][0-9]* tasks=[1-9][0-9]*'])
    if tag!='mac' and not report:patterns.append(rf'SWB_CACHE {tag} Cache/ModuleCache\.noindex/Session\.modulevalidation')
    patterns.extend([f'SWB_SESSION_CLOSED {tag} 0',f'SWB_PLAN_PASS {tag} in-process'])
    if report:require(len(lines)==len(patterns),'unexpected number of report events')
    ordered(lines,patterns)
    row,=[line for line in lines if line.startswith('SWB_CLOSURE ')]
    require(sorted(row.split()[-1].split(','))==['T1','T2','T3'],'missing or extraneous dependencies')

def verify_report(file,sim=False):
    require(file.stat().st_size<=65536,'report too large')
    def unique(pairs):
        require(len(pairs)==len(dict(pairs)),'repeated JSON field')
        return dict(pairs)
    data=json.loads(file.read_bytes(),object_pairs_hook=unique)
    require(isinstance(data,dict),'invalid report')
    require(set(data)=={'schema','environment','system','platform','recorded','passed','attempt'},'unknown report format')
    tag='sim' if sim else 'device'
    require(type(data['schema'])==int and data['schema']==1 and data['environment']==tag and
            type(data['platform'])==int and data['platform']==(7 if sim else 2),'report platform mismatch')
    require(type(data['attempt'])==int and data['attempt']>0 and (not sim or data['attempt']==2) and data['passed'] is True,'session failed or incomplete')
    require(isinstance(data['system'],str) and re.fullmatch(r'\d{2}\.\d+(\.\d+)?',data['system']) and int(data['system'].split('.')[0])>=18,'invalid OS')
    rows=data['recorded']
    require(isinstance(rows,list) and all(type(r)==str and '/' not in r and '\n' not in r and len(r)<256 for r in rows),'invalid events')
    verify_plan(rows,tag,report=True)
    print('ORCHID_BUILD_REPORT_PASS',tag,data['system'],data['attempt'],'self-report only')
    return data

def inspect(folder):
    def read(name):return (folder/name).read_text(encoding='utf-8',errors='replace')
    def load(name):return json.loads(read(name))
    require(re.fullmatch(r'SWBuild-(?:(?:plan-|client-)?(?:sim|mac|device)|app(?:-sim|-device)?)-(?:macos-26|xcode-27)',folder.name),'unexpected scope directory')
    mode=folder.name[len('SWBuild-'):].rsplit('-',2)[0]
    tags=['sim','device'] if mode=='app' else [mode.split('-')[-1]]
    env=read('host.txt')
    require('Target: arm64-apple-macosx' in env and REV in env and 'Xcode ' in env and 'Swift version ' in env,'unrecognized toolchain')
    pins=load('Package.resolved')['pins']
    require(len(pins)==8 and digest(json.dumps(pins,sort_keys=True).encode())==PINS,'changed Swift Build dependencies')
    log=read('study.log').splitlines()
    require('PROJECT_RESOLVED 8' in log and log[-1]=='SWBUILD_VALIDATED '+mode,'incomplete run')
    result=load('result.json')
    app=mode.startswith('app')
    for tag in tags:
        products=['OrchidBuild'] if app else ['PlanTest'] if mode.startswith(('plan-','client-')) else ['ProjectTest','ServiceTest']
        if tag=='sim':
            selected=load('selected.json')
            require('iPad Pro' in selected['device'] and '(M4)' in selected['device'],'unexpected simulator')
        for product in products:
            key=tag+'-'+product
            binaries=[row.split() for row in log if row.startswith('SWBUILD_PRODUCT '+key+' ')]
            require(len(binaries)==1 and len(binaries[0])==4 and int(binaries[0][2])>1000000 and
                re.fullmatch(r'[0-9a-f]{64}',binaries[0][3]),'missing binary fingerprint '+key)
            require('RESULT '+key+' 0' in log and "Build of product '"+product+"' complete!" in read(key+'.log'),'product was not built')
            meta=read(key+'.txt')
            platform={'mac':'MACOS','device':'IOS','sim':'IOSSIMULATOR'}[tag]
            require(re.findall(r'^\s*platform (\S+)',meta,re.M)==[platform] and
                re.findall(r'^\s*minos (\S+)',meta,re.M)==[('15.0' if tag=='mac' else '18.0')],'incorrect Mach-O target '+key)
            require('libswiftCore.dylib' in meta and 'Foundation.framework/' in meta and 'AppKit.framework/' not in meta,'invalid Swift product')
            if not app:
                wanted={'built':True}
                if tag!='device':wanted['executed']=True
                require(result[product]==wanted,'incorrect run statement')
                if tag=='device':
                    require(not (folder/('invoke-'+key+'.log')).exists() and not any('invoke-device' in s for s in log),'unexpected device execution claim')
                    continue
                run=read('invoke-'+key+'.log').splitlines()
                require('RESULT invoke-'+key+' 0' in log,'process failed')
                if product=='ProjectTest':ordered(run,[rf'SWBUILD_MODEL_PASS {tag} 12 Orchard 1 2 Score\.swift,Window\.m duplicate-rejected'])
                elif product=='ServiceTest':ordered(run,[f'SWBUILD_SERVICE_BEGIN {tag}',f'SWBUILD_SERVICE_PING {tag}',
                        f'SWBUILD_SERVICE_STATISTICS {tag} [1-9][0-9]*',f'SWBUILD_SERVICE_PASS {tag} in-process 0'])
                else:verify_plan(run,tag,client=mode.startswith('client-'))
            else:
                record=load(tag+'-bundle.json')
                require(record['arch']=='arm64' and record['tag']==tag and len(record['specs'])==132 and
                    'UIKit.framework/UIKit' in meta,'wrong client')
                if tag=='sim':
                    require(result[tag]=='executed','simulator test not completed')
                    ui=read('ui.log').splitlines()
                    ordered(ui,['SWB_VIEW_PASS 1','SWB_VIEW_PASS 2',r'\*\* TEST SUCCEEDED \*\*'])
                    report=verify_report(folder/'Orchid-build.json',True)
                    live=[line.split('ORCHID_SWB ',1)[1] for line in read('events.log').splitlines() if 'ORCHID_SWB ' in line]
                    pivots=[i for i,line in enumerate(live) if line.startswith('SWB_PIF_READY ')]
                    require(len(pivots)==2,'expected two independent sessions')
                    for start,stop in zip(pivots,pivots[1:]+[len(live)]):
                        verify_plan(live[start:stop],'sim')
                    require((report['system']+'.').startswith(selected['platform']+'.'),'simulator runtime differs')
                    for i in ['1','2']:
                        img=(folder/('BuildRun-'+i+'.png')).read_bytes()
                        require(img.startswith(b'\x89PNG\r\n\x1a\n') and len(img)>10000,'screenshot')
                else:
                    path=folder/'OrchidBuild-resign.ipa'
                    require(result[tag]=='packaged' and record['ipa']==digest(path.read_bytes()) and
                            record['size']==path.stat().st_size,'device build statement')
                    compiled,=snapshot(path)
                    require(not compiled['ent'] and compiled['info']['MinimumOSVersion']=='18.0','unexpected capabilities')
                    require({k:v for k,v in compiled['resources'].items() if k.endswith('.xcspec')}==record['specs'],'changed specs')
                    with zipfile.ZipFile(path) as z:
                        prefix='Payload/OrchidBuild.app/'
                        notices=z.read(prefix+'Notices.txt')
                        require(record['binary']==digest(z.read(prefix+'OrchidBuild')) and record['resources']==digest(notices),'packaged code or notice changed')
                        for rev in [REV]+[p['state']['revision'] for p in pins]:
                            require(('Revision '+rev).encode() in notices,'missing source revision')
    print('SWBUILD_REPLAY_PASS',mode,'targets',tags,'pins',len(pins),'device execution untested')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',type=Path)
    parser.add_argument('--device-report',action='store_true')
    args=parser.parse_args()
    if args.device_report:verify_report(args.input)
    else:inspect(args.input)
