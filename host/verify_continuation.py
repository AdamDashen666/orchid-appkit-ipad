"""Replay six stock Xcode series. Process observations are separate from iOS installation."""
from pathlib import Path
from collections import Counter
import argparse, json
from verify_entry import inspect
from verify_install import require, sha, verify_install, verify_pair, verify_extension, TESTED_INSTALL_VERSIONS
from verify_preflight import sample, closure, output
from verify_frameworks import check, LIBRARIES
from verify_types import check as type_check
from verify_loader import check as graph_check
from verify import inspect as host_check

def read(p):
    def unique(pairs):
        require(len(dict(pairs))==len(pairs),'duplicate JSON key')
        return dict(pairs)
    return json.loads(p.read_bytes(),object_pairs_hook=unique)

def verify_logs(log,pid):
    host,sim=log['host'],log['sim']
    require(host['status']==sim['status']==sim['events']==0 and not sim['assertions'],'invalid simulator comparison')
    claims=host['assertions']
    require(0<len(claims)<=host['events'] and {'assertion','xpc'}<=set(host['tags']),'no host assertions')
    for row in claims:
        require(row['pid']==pid and row['sender']=='libxpc.dylib' and
                {'assert','xpc'}<=set(row['markers']),'unrelated assertion')

def policies(folder,control,data=None):
    if data is None:data=read(folder/'policy.json')
    require(data['simulator']==control['simulator'] and sha(data['launcher']),'unknown policy origin')
    host=control['macControl']['system']
    log=(folder/'entry.log').read_text(encoding='utf8').splitlines()
    rows=data['cases']
    locations=['Loose','Deep','Flat','Contents','Normal','Agent','Background','Repeat','DeepAgain']
    require([r['name'] for r in rows]==locations and log.count('POLICY_COMPLETE 9')==1,'policy matrix')
    inputs=[None,'Layer/Other/Bin','Studio.app','Studio/Contents/MacOS']+['Studio.app/Contents/MacOS']*4+['Layer/Other/Bin']
    keys=[None]*4+[{},dict(LSUIElement=True),dict(LSBackgroundOnly=True),{},None]
    cases=[]
    pids=set()
    for r,layout,settings in zip(rows,inputs,keys):
        name=r['name']
        require((r['path'],r['keys'])==(layout,settings) and r['before']==r['after']==data['launcher'],'policy input changed')
        for mode in ('direct','spawn'):
            trial=r[mode]
            failed=mode=='spawn' and name in ['Normal','Agent','Contents','Repeat']
            stages=['main'] if failed else ['main','shared','launched','visible','finished']
            steps=trial['steps']
            require(stages==[s['stage'] for s in steps] and trial['exit']==(134 if failed else 0) and
                    trial['signal6'] is failed,'unexpected activation behavior')
            require(log.count(f"POLICY_TRIAL {name} {mode} {trial['exit']} {stages}")==1,'log mismatch')
            pid=steps[0]['pid']
            require(type(pid)==int and pid>0 and pid not in pids,'reused pid')
            pids.add(pid)
            for s in steps:
                require(s['pid']==pid and s['target']=='Mac' and s['system']==host and
                        s['simKey'] is (mode=='spawn'),'process changed')
                require(s['visible'] is (s['stage'] in ['visible','finished']),'unexpected window state')
                require(s['app'] is (settings is not None or name=='Flat') and
                    all(s[k] is (settings is not None) for k in ('package','identifier','principal')),'bundle differs')
            if failed:verify_logs(trial['systemLog'],pid)
            for report in trial.get('reports',[]):
                require(failed and report['pid']==pid and report['code']==6,'inconsistent policy crash record')
            cases.append(dict(control=name,mode=mode,process=pid,macOS=host,exit=trial['exit'],
                            visible=steps[-1]['visible'],lastStage=stages[-1],reports=len(trial.get('reports',[])),
                            sha256=r['after']))
    print('POLICY_REVIEW',len(cases),'Mac controls, aborts',sum(r['exit']!=0 for r in cases))
    return cases

def aborts(folder,hashes,entry):
    records=inspect(folder,hashes,d=entry,matched_abort_stack=True)
    require([r['version'] for r in records]==['27.1','27.3'],'missing version pair')
    for row in records:
        trial=entry['trials']['Xcode-'+row['version']]
        require(all(s['imageProbe']==0 for p in trial['observations'] for s in p['observer']),'image observation error')
        verify_logs(trial['systemLog'],row['pid'])
        report,=trial['reports']
        require(report['origin']=='user','not a host report')
        frames=report['frames']['systemFrames']
        markers=[('libsystem_c.dylib','abort'),('mac/HIServices','register'),('mac/HIServices','process'),
                 ('mac/AppKit','NSMenu'),('mac/AppKit','sharedApplication'),('mac/AppKit','applicationmain')]
        pos=0
        for f in frames:
            if pos<len(markers) and markers[pos][0]==f['image'] and markers[pos][1] in f['tags']:pos+=1
        require(pos==len(markers),'incomplete abort stack')
        row['liveImages']=' '.join(sorted({name for p in trial['observations'] for s in p['observer'] for name in s['images']}))
        row['reportImages']=' '.join(sorted(report['observed']))
        row['registrationFrames']=sum(f['image']=='mac/HIServices' and 'register' in f['tags'] for f in frames)
    print('MAC_REPORT_REVIEW',[(r['version'],r['status'],r['registrationFrames']) for r in records])
    return records

def graph_controls(root,target,stored,probes):
    details,link,api,desktop,extensions={},{},{},{},{}
    names={x.strip() for x in (root/'iphoneos-exports.txt').read_text(encoding='utf8').splitlines() if x.startswith('_')}
    require(len(names)>60,'incomplete compatibility framework export list')
    for file in sorted((root/'Graph').glob('*/closure-*.json')):
        rows=closure(file,stored,list(probes.values()))
        version=rows[0]['version']
        if version in details:require(details[version]==rows,'conflicting closure results')
        details[version]=rows
        graph=read(file.parent/('loader-'+version+'.json'))
        link[version]=graph_check(graph,names)
        api[version]=type_check(version,read(root/'Mac'/version/('types-'+version+'.json')),graph)
    for file in sorted((root/'Mac').glob('*/ide.json')):
        item=host_check(file.parent,gui=True)
        v=item['version']
        require(v==file.parent.name and v not in desktop,'wrong Mac control')
        desktop[v]=dict(version=v,editorStops=len(item['editor']),guiProgram=item['guiBuild']['executed']['info'],
                        guiSHA256=item['guiBuild']['sha256'],cliProgram=item['cli'],record=item['observationSHA256'])
    pairs=[]
    for file in sorted((root/'Extensions').glob('*/prefix.json')):
        pairs.append(dict(source=file.parent.name,**verify_pair(read(file))))
    require(len(pairs)==4 and len({p['simulator'] for p in pairs})==3,'missing paired extension observations')
    for file in sorted((root/'Extensions').glob('*/extensions-*.json')):
        data=read(file)
        row=verify_extension(data)
        require(extensions.setdefault(data['version'],row)==row,'ambiguous metadata')
    require(all(set(x)==set(stored) for x in [details,api,link,desktop,extensions]),'missing six-version controls')
    for label,collection in [('closure',details),('sdk-types',api)]:
        output(target/(label+'.csv'),[r for v in sorted(stored) for r in collection[v]])
    for label,collection in [('dependencies',link),('desktop',desktop),('extensions',extensions)]:
        output(target/(label+'.csv'),[collection[v] for v in sorted(stored)])
    output(target/'extension-pairs.csv',pairs)
    print('ORIGINAL_XCODE_CONTROL_PASS',len(desktop),'Mac GUI and CLI pairs,',sum(len(a) for a in api.values()),'SDK comparisons')

def audit(root,target,graphs=True):
    target.mkdir(parents=True,exist_ok=True)
    stored={}
    installs=[]
    for file in sorted((root/'Install').glob('*/installs.json')):
        data=read(file)
        installs.extend(verify_install(data))
        require(data['version'] not in stored,'duplicate installation')
        stored[data['version']]=data['initialSHA256']
    require(tuple(sorted(stored))==TESTED_INSTALL_VERSIONS,'six installation versions expected')
    output(target/'install.csv',installs)
    probes={}
    for file in sorted((root/'Preflight').glob('*/preflight.json')):
        for row in sample(file.parent,stored):
            key=row['version'],row['name']
            if key in probes:require(probes[key]==row,'preflight changed across time')
            probes[key]=row
    require(len(probes)==42,'expected 42 independently checked inputs')
    output(target/'preflight.csv',list(probes.values()))
    trials={}
    control=[]
    for file in sorted((root/'Load').glob('*/read.json')):
        rows=check(file.parent,None)
        for ver,origin in read(file)['originals'].items():
            require(origin['sha']==stored[ver],'launchers differ')
        for row in rows:
            if row['version']=='control':
                control.append(row)
                continue
            key=row['version'],row['image']
            probe=probes[key]
            require((row['preflight'],row['sha256'],row['system'])==
                (probe['simulator'],probe['sha256'],probe['system']),'different framework')
            require(key not in trials,'repeated observation')
            trials[key]=row
    require(set(trials)=={(v,k) for v in stored for k in LIBRARIES} and len(control)==9,'incomplete loader coverage')
    output(target/'frameworks.csv',list(trials.values()))
    output(target/'controls.csv',control)
    print('ACTUAL_LOAD_REVIEW',len(trials),dict(Counter((r['preflight'],r['opened'],r['result']) for r in trials.values())))
    folder=root/'Entry'
    entry=read(folder/'entry.json')
    output(target/'processes.csv',aborts(folder,stored,entry))
    output(target/'layout.csv',policies(folder,entry))
    if graphs:graph_controls(root,target,stored,probes)
    return stored

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('target',type=Path)
    p.add_argument('--without-graphs',action='store_true')
    args=p.parse_args()
    audit(args.root,args.target,not args.without_graphs)
