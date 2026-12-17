"""Review simctl command experiments. Reject misattribution of host execution to iPadOS."""
from pathlib import Path
from verify_install import require,sha,VERSIONS
import argparse,json,csv,re

def stock_hashes(installs):
    digest={}
    for p in installs.glob('*/*/installs.json'):
        d=json.loads(p.read_bytes())
        require(d['version'] not in digest and sha(d['initialSHA256']) and d['initialSHA256']==d['finalSHA256'],'conflicting install sample')
        digest[d['version']]=d['initialSHA256']
    require(sorted(digest)==list(VERSIONS),'missing original samples')
    return digest

def inspect(folder,digest,d=None,*,matched_abort_stack=False):
    if d is None:d=json.loads((folder/'entry.json').read_bytes())
    log=(folder/'entry.log').read_text(encoding='utf8').splitlines()
    require('(M4)' in d['simulator']['device'] and 'spawn' in (folder/'usage.txt').read_text(encoding='utf8'),'missing simulator input')
    platform=d['simulator']['platform']
    cases=d['trials']
    require('ENTRY_EXPERIMENT_COMPLETE '+str(len(cases)) in log,'uncompleted test')
    require(len(cases)>=3 and {'sim','mac'}<=set(cases),'missing controls')
    for name,row in cases.items():
        require(sha(row['sha256']) and row['sha256']==row['finalSHA256'],'modified test executable')
        require(not row['timeout'],'ambiguous timeout')
        prefix='ENTRY_OBSERVED '+name+' '+str(row['exit'])+' False '+str(len(row['reports']))+' '
        require([s for s in log if s.startswith(prefix)]==[prefix+str(row['messages'][:2])],'different log results')
    def control(key):
        v=cases[key]
        require(v['exit']==0 and len(v['control'])==1 and not v['reports'],'failed control')
        return v['control'][0]
    device=control('sim')
    mac=control('mac')
    host=d['macControl']
    require(host['target']==mac['target']=='macos' and mac['system']==host['system'],'unexpected Mac control')
    require(device['target']=='simulator' and device['system']!=mac['system'] and device['system'].startswith('Version '+platform+' '),'unexpected simulator control')
    require(host['hasSimulatorKey']==0 and device['hasSimulatorKey']==mac['hasSimulatorKey']==1,'invalid environment controls')
    for row,expected in [(device,1),(mac,0),(host,0)]:
        require(row['foundationFromRuntime']==expected,'Foundation origin mismatch')
    if 'window' in cases:
        expected=['main','application','launched','displayed','finished']
        require([x['stage'] for x in d['macWindowControl']]==expected and d['macWindowControl'][-1]['visible'],'missing AppKit host control')
        window=cases['window']
        steps=[x['stage'] for x in window['control']]
        require(steps==expected[:len(steps)] and all(x['system']==mac['system'] for x in window['control']),'window environment mismatch')
        if window['exit']==0:
            require(steps==expected and window['control'][-1]['visible'],'unfinished window test')
        print('WINDOW_COMMAND_CONTROL',platform,window['exit'],steps)
    result=[]
    for key in sorted(set(cases)-{'mac','sim','window'}):
        require(key.startswith('Xcode-') and key[6:] in digest,'unrecognized launcher')
        version=key[6:]
        sample=cases[key]
        require(sample['sha256']==digest[version],'executable differs from installation test')
        require(not sample['control'] and sample['exit']==134 and any('signal 6' in msg for msg in sample['messages']),'unexpected process result')
        rows=sample['observations']
        require(rows and all(s['seconds']>=0 for s in rows) and all(p['seconds']<=q['seconds'] for p,q in zip(rows,rows[1:])),'invalid observation times')
        obs=[app for s in rows for app in s['observer']]
        pids={app['pid'] for app in obs}
        require(len(pids)==1 and min(pids)>0,'missing or multiple processes')
        require(all(app['observer']==0 and app['macWindows']==0 and app['macLaunchFinished'] is False for app in obs),'unexpected visible Mac app')
        images={lib for app in obs for lib in app['images']}
        if matched_abort_stack:
            # Short-lived processes may only have the main image present at
            # sampling time. This separate mode requires a matching crash
            # record with a Mac-only stack. It makes no DVTFoundation claim.
            require('app/Xcode' in images and len(sample['reports'])==1,'no matched abort report')
            frame=sample['reports'][0].get('frames',{})
            require({'IDEKit','Xcode','mac/AppKit'}<=set(frame.get('source',[])) and
                    'mac/HIServices' in frame.get('triggered',[]) and
                    {'NSApplicationMain','NSMenu','abort'}<=set(frame.get('api',[])),'incomplete Mac stack')
        else:
            require({'app/Xcode','app/IDEKit','app/DVTFoundation'}<=images,'missing application images')
        hostlog=sample['systemLog']['host']
        simlog=sample['systemLog']['sim']
        require(hostlog['status']==simlog['status']==0 and hostlog['events']>0 and simlog['events']==0 and 'assertion' in hostlog['tags'],'log comparison failed')
        require((folder/(key+'.png')).stat().st_size>10000,'missing simulator screenshot')
        reports=sample['reports']
        for report in reports:
            require(report['pid'] in pids and report['exception']=='EXC_CRASH' and report['namespace']=='SIGNAL' and report['code']==6,'crash PID or reason differs')
            require({'AppKit','IDEKit','Xcode'}<=set(report['observed']) and 'UIKitCore' not in report['observed'],'unexpected libraries')
            if 'frames' in report:
                f=report['frames']
                require(type(f.get('source'))==list and type(f.get('triggered'))==list and type(f.get('api'))==list,
                        'no stack observations')
                require('Xcode' in f['source'] and 'IDEKit' in f['source'] and 'mac/AppKit' in f['source'] and
                    not any(s.startswith('sim/') for s in f['source']),'process origins do not match a Mac launch')
        frames={name for r in reports for name in r.get('frames',{}).get('api',[])}
        result.append(dict(version=version,simulator=platform,host=host['system'],seconds=rows[-1]['seconds'],status=sample['exit'],
                      pid=next(iter(pids)),matchedSamples=len(obs),macVisibleWindows=max(r['macWindows'] for r in obs),
                      hostEvents=hostlog['events'],simulatorEvents=simlog['events'],matchedReports=len(reports),
                      observedAPIs=' '.join(sorted(frames)),hostMarkers=' '.join(sorted(hostlog['tags'])),
                      windowControlExit=cases['window']['exit'] if 'window' in cases else '',sha256=sample['sha256']))
    return result

def export(folder,installs,target,full=False):
    inputs=stock_hashes(installs)
    rows=[]
    for p in sorted(folder.glob('Entry-*/entry.json')):
        rows.extend(inspect(p.parent,inputs))
    versions=[d['version'] for d in rows]
    require(rows and len(versions)==len(set(versions)),'duplicate or missing observations')
    if full:require(sorted(versions)==list(VERSIONS),'incomplete direct entry matrix')
    with target.open('w',encoding='utf-8-sig',newline='') as fp:
        table=csv.DictWriter(fp,fieldnames=rows[0].keys())
        table.writeheader();table.writerows(rows)
    print('ORIGINAL_COMMAND_RECORDS',versions,'process reports',sum(x['matchedReports'] for x in rows),'no confirmed iPad launches')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('folder','installs','target'):parser.add_argument(key,type=Path)
    parser.add_argument('--full',action='store_true')
    export(**vars(parser.parse_args()))
