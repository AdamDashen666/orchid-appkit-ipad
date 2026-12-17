"""Offline audit of an actual Swift Build + embedded compiler run and exported products."""
from pathlib import Path
import sys,re,json,hashlib,zipfile,argparse
if Path(__file__).parent.name=='swbuild':
    root=Path(__file__).resolve().parents[2]
    sys.path[:0]=[str(root/'native'),str(root/'scripts')]
from verify_swbuild import REV,PINS,ordered,digest
from check_ipa import require
from compare_signing import snapshot
from check_export import check_export
import engine_inspect

def tags_from_log(text):
    return [s.split('ORCHID_FORGE ',1)[1] for s in text.splitlines() if 'ORCHID_FORGE ' in s]

def recorded(folder):
    raw=(folder/'events.log').read_text(encoding='utf8')
    tags=tags_from_log(raw)
    pids=set(re.findall(r'OrchidForge\[(\d+):',raw))
    audit=folder/'Forge-Audit.json'
    log=(folder/'study.log').read_text(encoding='utf8').splitlines()
    proof=[s for s in log if s.startswith('FORGE_AUDIT ')]
    if not audit.exists():
        require(not proof and len(pids)==1,'missing simulator records or different app processes')
        return tags
    def unique(pairs):
        require(len(pairs)==len(dict(pairs)),'duplicate record field')
        return dict(pairs)
    require(400<audit.stat().st_size<=65536 and proof==['FORGE_AUDIT '+digest(audit.read_bytes())],'audit changed')
    d=json.loads(audit.read_bytes(),object_pairs_hook=unique)
    require(set(d)=={'schema','pid','target','transactions'} and type(d['schema'])==int and d['schema']==1 and d['target']=='sim'
            and type(d['pid'])==int and d['pid']>0 and pids<={str(d['pid'])},'invalid audit metadata')
    groups=d['transactions']
    require(isinstance(groups,list) and len(groups)==3,'missing transactions')
    for i,rows in enumerate(groups,1):
        require(isinstance(rows,list) and len(rows)>2 and rows[0]=='BEGIN '+str(i)
                and rows[-1]=='END '+str(i)+' '+str(int(i!=2)),'transaction boundaries')
        require(all(isinstance(v,str) and 1<=len(v)<230 and '\n' not in v and '\r' not in v for v in rows),'bad audit row')
    full=sum(groups,[])
    # Unified logging can drop an arbitrary prefix or all entries. Compare
    # every row that survived, without interpolating any missing system data.
    it=iter(full)
    require(all(any(t==v for v in it) for t in tags),'simulator audit and system events disagree')
    print('FORGE_SIM_RECORDS','app',len(full),'system',len(tags))
    return full

def events(tags):
    require([s for s in tags if s.startswith(('BEGIN ','END '))]==
        ['BEGIN 1','END 1 1','BEGIN 2','END 2 0','BEGIN 3','END 3 1'],'wrong transaction order')
    actual=[]
    for i in range(1,4):
        success=i!=2
        rows=tags[tags.index('BEGIN '+str(i))+1:tags.index('END '+str(i)+' '+str(int(success)))]
        core=[r'FORGE_MEMBERS Orchard Score\.swift Window\.m excluded=1',r'FORGE_INPUT [a-f0-9]{64}',
              'SWB_CLOSURE sim T1,T2,T3',r'SWB_REGISTRY sim orchid orchid1\.0',
              r'SWB_OP sim description succeeded events=[1-9]\d* tasks=[1-9]\d*']
        values={}
        for tool,title,file in [('Swift','Model','Swift.o'),('Clang','Views','Window.o'),('LLD','Orchard','Orchard.ipa')]:
            code='0' if success else '1'
            targets=['device','sim'] if success else ['device']
            for target in targets:
                core+=['FORGE_TOOL arm64-apple-ios17\\.0'+('-simulator' if target=='sim' else ''),
                       'FORGE_TOOL '+tool+r' +'+code+r' +\d+ ms']
            core.append('FORGE_PHASE '+title+' status='+code)
            if not success:break
            for target in targets:
                name=target+'/'+file
                core.append('FORGE_FILE '+re.escape(name)+r' [1-9]\d+ [a-f0-9]{64}')
        core.append('SWB_OP sim aggregate '+('succeeded' if success else 'failed')+r' events=[1-9]\d* tasks=[1-9]\d*')
        if success:
            core+=['SWB_SESSION_CLOSED sim 0']+[r'FORGE_SAVED Orchard-0'+str(1 if i==1 else 2)+kind+r' [a-f0-9]{64}'
                    for kind in [r'\.ipa',r'\.sim\.zip']]+['SWB_PLAN_PASS sim in-process']
        require(len(rows)==len(core),'incorrect stage count '+str(i))
        for row,pattern in zip(rows,core):
            require(re.fullmatch(pattern,row),'incorrect stage '+row[:80])
            if row.startswith('FORGE_FILE '):
                _,name,count,h=row.split()
                values[name]=(int(count),h)
            if row.startswith('FORGE_SAVED '):
                _,name,h=row.split()
                values[name]=h
        actual.append((rows[1].split()[1],values))
    for target in ('device/','sim/'):
        for obj,stable in [('Swift.o',False),('Window.o',True),('Orchard.ipa',False)]:
            require((actual[0][1][target+obj][1]==actual[2][1][target+obj][1])==stable,'unexpected changed code '+obj)
    return actual

def inspect(folder,editor=None,emulate=False):
    def read(k):return (folder/k).read_text(encoding='utf8',errors='replace')
    def load(k):return json.loads(read(k))
    env=read('host.txt')
    require('Target: arm64-apple-macosx' in env and REV in env and 'Xcode ' in env,'unrecognized host')
    pins=load('Package.resolved')['pins']
    require(digest(json.dumps(pins,sort_keys=True).encode())==PINS,'changed compiler package checkout')
    log=read('study.log').splitlines()
    require(load('result.json')=={'sim':'executed','device':'packaged'} and log[-1]=='SWBUILD_VALIDATED forge','incomplete workflow')
    chosen=load('selected.json')
    require('iPad Pro' in chosen['device'] and '(M4)' in chosen['device'],'unexpected simulator')
    require('PROJECT_RESOLVED 8' in log,'missing pinned inputs')
    for k,plat in [('sim','IOSSIMULATOR'),('device','IOS')]:
        name=k+'-OrchidForge'
        build=read(name+'.log')
        require("Build of product 'OrchidForge' complete!" in build and 'RESULT '+name+' 0' in log,'package build failed')
        link=read(name+'.txt')
        require(re.findall(r'^\s*platform (\w+)',link,re.M)==[plat] and re.findall(r'^\s*minos (\S+)',link,re.M)==['18.0'] and
            'UIKit.framework/UIKit' in link and 'AppKit.framework/' not in link,'wrong platform')
        record=load(k+'-bundle.json')
        if (folder/'Forge-Audit.json').is_file():
            sdk,=re.findall(r'^\s*sdk (\S+)',link,re.M)
            require(log.count('SWB_PRODUCT_SDK '+name+' '+plat+' '+sdk)==1 and
                    int(sdk.split('.')[0])>=26,'unverified SDK')
        require(record['tag']==k and record['arch']=='arm64' and len(record['specs'])==132 and
                log.count('SWB_APP_PACKED '+k+' arm64 132 '+record['binary'])==1,'missing client metadata')
        if '-Wincompatible-sysroot' in build:print('FORGE_RECORDED_WARNING',k,'-Wincompatible-sysroot')
    require(load('sim-bundle.json')['specs']==record['specs'],'configuration differs')
    require('INSTALL_OWN_CONFIRMED org.localtest.orchidforge 2 '+load('sim-bundle.json')['binary'] in log,'wrong installed client')
    children=[s.split()[-1] for s in log if s.startswith('INSTALL_OWN_CONFIRMED org.localtest.orchidchild 1 ')]
    require(len(children)==len(set(children))==2,'child not replaced')
    actual=events(recorded(folder))
    ipa=folder/'OrchidForge-resign.ipa'
    require(ipa.stat().st_size==record['size'] and digest(ipa.read_bytes())==record['ipa'],'changed archive')
    app,cc=snapshot(ipa)
    if app['info']['CFBundleVersion']!='1':
        require((folder/'Forge-Audit.json').is_file(),'new client must supply simulator records')
    require(not app['ent'] and not cc['ent'] and app['info']['CFBundleIdentifier']=='org.localtest.orchidforge' and
        app['info']['MinimumOSVersion']=='18.0' and cc['info']['CFBundleExecutable']=='OrcCC','wrong client')
    require({k:v for k,v in app['resources'].items() if k.endswith('.xcspec')}==record['specs'],'changed spec bundle')
    engine=engine_inspect.inspect(engine_inspect.read(ipa)[0],packaged=True)
    origin=load('source-compiler.json')['source-engine.zip']
    require(engine==load('packaged-compiler.json')[ipa.name] and engine['text']==origin['text'] and
        engine['abi']==origin['abi'] and engine['textBytes']==origin['textBytes'] and len(engine['abi'])==4 and
        read('engine-source.txt').split()[1]==origin['sha256'],'compiler provenance')
    with zipfile.ZipFile(ipa) as z:
        get=lambda p:z.read('Payload/OrchidForge.app/'+p)
        require(digest(get('OrchidForge'))==record['binary'] and digest(get('Notices.txt'))==record['resources'],'wrong packaged files')
        for pin in [REV]+[p['state']['revision'] for p in pins]:
            require(('Revision '+pin).encode() in get('Notices.txt'),'missing revision in notices')
        original=get('Native/Examples/Score.swift')
        changed=get('Native/Updated.swift')
        require([t[0] for t in actual]==[digest(s) for s in [original,changed+b'\n#error("Orchid test error")\n',changed]],'source differs')
        require(b'Excluded.swift' in get('Native/Examples/Orchard.xcodeproj/project.pbxproj'),'missing excluded input')
    for i,name in enumerate(['Forge','FirstChild','SecondChild']):
        rows=read(name+'UI.log').splitlines()
        markers=[r'FORGE_UI_PASS 1 original',r'FORGE_DETAIL .*error: Orchid test error',r'FORGE_UI_PASS 2 invalid',
                 r'FORGE_UI_PASS 3 updated'] if not i else [r'FORGE_CHILD_PASS 42 49 42' if i==1 else r'FORGE_CHILD_PASS 45 52 45']
        ordered(rows,markers+['\\*\\* TEST '+('EXECUTE ' if i else '')+'SUCCEEDED \\*\\*'])
        require(any('Executed 1 test, with 0 failures' in row for row in rows) and
                not any(' FAILED **' in row for row in rows),'XCTest failed')
    for screen in ['Forge-1','Forge-2','Forge-3','Child-49','Child-52']:
        data=(folder/(screen+'.png')).read_bytes()
        require(data.startswith(b'\x89PNG\r\n\x1a\n') and len(data)>12000,'missing screenshot '+screen)
    arithmetic=0
    for i,idx in [(1,0),(2,2)]:
        for sim in [False,True]:
            path=folder/(f'Orchard-0{i}.'+('sim.zip' if sim else 'ipa'))
            report=actual[idx][1]
            h=digest(path.read_bytes())
            require(report[path.name]==h and report[('sim/' if sim else 'device/')+'Orchard.ipa']==(path.stat().st_size,h),'different product')
            code=check_export(path,sim)
            if editor is not None and not sim:
                require(code==check_export(editor/('Orchard-01.ipa' if i==1 else 'Orchard-03.ipa')),'editor differs')
            if emulate:
                from arm64_math import check
                m=check(path,'Orchard',i==2)
                require(m['platform']==(7 if sim else 2),'wrong CPU target')
                arithmetic+=len(m['cases'])
    print('FORGE_VERIFIED',chosen,'arithmetic',arithmetic,'2 exports, 1 Swift error, simulator interaction only')

def test_bad(folder):
    rows=recorded(folder)
    events(rows)
    count=0
    for i,row in enumerate(rows):
        for n in (0,2):
            bad=rows[:i]+[row]*n+rows[i+1:]
            try:events(bad)
            except ValueError:count+=1
            else:raise ValueError('accepted damaged record '+str(i))
    print('FORGE_NEGATIVES_PASS',count)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--editor',type=Path)
    p.add_argument('--emulate',action='store_true')
    args=p.parse_args()
    inspect(args.folder,args.editor,args.emulate)
    test_bad(args.folder)
