"""Run an unmodified executable via the hosted Mac's simctl spawn diagnostic.
This is separate from App installation. A Mac process is not an iPad launch.
No custom loader, injected code, entitlements, system changes, or Apple binary output.
"""
from pathlib import Path
import subprocess,os,re,time,json,plistlib
from install import cli,run,create,require,digest
from sdk_types import newest,app_version

OUT=Path('out')
WORK=Path('work')
LOGS=Path.home()/'Library/Logs/DiagnosticReports'

def safe(s):
    s=s.replace(str(Path.cwd()),'<lab>').replace(str(Path.home()),'<home>')
    s=re.sub(r'[a-fA-F0-9]{8}-(?:[a-fA-F0-9]{4}-){3}[a-fA-F0-9]{12}','<uuid>',s)
    return s[:520]

def diagnostic(s):
    words=('not loaded','no such file','error','unsupported','platform','architecture','missing','signal','spawn','denied','invalid',
        'reason:','dyld','symbol not found','incompatible','abort','killed','exit code','failed','terminate','not permitted')
    return [safe(line) for line in s.splitlines() if any(w in line.lower() for w in words)][:9]

def crashes(exe,start):
    reports=[]
    if not LOGS.is_dir():return reports
    for p in LOGS.glob(exe.name+'*.ips'):
        try:
            if p.stat().st_mtime<start or p.stat().st_size>12000000:continue
            d=json.loads(p.read_text().split('\n',1)[1])
            if d.get('procName')!=exe.name or not d.get('pid'):continue
            if d.get('procPath') and Path(d['procPath']).resolve()!=exe.resolve():continue
            term=d.get('termination',{})
            images={r.get('name') for r in d.get('usedImages',[])}
            reports.append(dict(pid=d['pid'],code=term.get('code'),namespace=term.get('namespace'),
                exception=d.get('exception',{}).get('type'),platform=d.get('platform'),
                details=diagnostic('\n'.join(map(str,term.get('details',[])+term.get('reasons',[])))),
                observed=sorted(images&{'dyld_sim','dyld','AppKit','UIKit','UIKitCore','Xcode','IDEKit','ServiceManagement'})))
        except (ValueError,IndexError,TypeError,OSError):continue
    return reports

def identify(exe):
    matches=[]
    for item in cli('ps','-ax','-o','pid=,comm=').splitlines():
        parts=item.strip().split(maxsplit=1)
        if len(parts)!=2 or not parts[0].isdigit() or Path(parts[1]).name!=exe.name:continue
        if Path(parts[1]).resolve()==exe.resolve():matches.append(int(parts[0]))
    return matches

def sample(exe):
    data=[]
    for pid in identify(exe):
        r=run(WORK/'State',str(pid),timeout=6)
        record={'pid':pid,'observer':r.returncode}
        if not r.returncode:
            d=json.loads(r.stdout)
            record.update(macLaunchFinished=d['started'],macWindows=sum(1 for w in d['windowList'] if w['displayed'] and w['sized']))
        data.append(record)
    return data

def trial(exe,device,key):
    start=time.time()
    before=digest(exe)
    require(not identify(exe),'a matching process is already running')
    args=['xcrun','simctl','spawn',device,str(exe.resolve())]
    if key.startswith('Xcode-'):args+=['-ApplePersistenceIgnoreState','YES']
    events=[]
    log=WORK/(key+'.txt')
    with log.open('wb') as f:
        proc=subprocess.Popen(args,stdout=f,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL)
        # A cold simctl client on a newly booted, contended hosted Mac can
        # take over a minute before the executable starts. Record this separately.
        observedAt=None
        for sec in (1,4,10,18,32,55,90,140,215):
            try:
                proc.wait(timeout=max(0.1,start+sec-time.time()))
            except subprocess.TimeoutExpired:pass
            events.append(dict(seconds=round(time.time()-start,2),observer=sample(exe)))
            if proc.poll() is not None:break
            if events[-1]['observer'] and observedAt is None:observedAt=time.time()
            if observedAt and time.time()-observedAt>16:break
        expired=proc.poll() is None
        if expired:
            # Stop the task-owned command monitor only. CoreSimulator owns the spawned process.
            proc.terminate()
            try:proc.wait(timeout=5)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
    text=log.read_bytes()[:32768].decode('utf8','replace')
    rows=[json.loads(line) for line in text.splitlines() if line.startswith('{') and '"target"' in line and line.endswith('}')]
    if key.startswith('Xcode-'):
        run('xcrun','simctl','io',device,'screenshot',OUT/(key+'.png'),timeout=155)
    if proc.returncode!=0:time.sleep(3)
    after=digest(exe)
    require(before==after,'executable hash changed')
    return dict(sha256=before,finalSHA256=after,exit=proc.returncode,timeout=expired,
        messages=diagnostic(text),control=rows,observations=events,reports=crashes(exe,start))

def main():
    require(os.getenv('RUNNER_ENVIRONMENT')=='github-hosted' and cli('uname','-m')=='arm64','needs a fresh ARM64 Mac runner')
    base=Path(cli('xcode-select','-p')).resolve().parents[1]
    apps=list(dict.fromkeys([base,newest()]))
    for app in apps:
        d=plistlib.loads((app/'Contents/Info.plist').read_bytes())
        require(app.parent==Path('/Applications') and d['CFBundleIdentifier']=='com.apple.dt.Xcode','unexpected host app')
    help=run('xcrun','simctl','help','spawn',timeout=160)
    require(help.returncode==0 and 'spawn' in help.stdout+help.stderr,'simctl spawn not supported')
    (OUT/'usage.txt').write_text(help.stdout+help.stderr)
    mac=WORK/'OrchidMacControl'
    sim=WORK/'OrchidSimControl'
    for dest,sdk,triple in ((mac,'macosx','arm64-apple-macos14.0'),(sim,'iphonesimulator','arm64-apple-ios17.0-simulator')):
        cli('xcrun','--sdk',sdk,'clang','-target',triple,'-fobjc-arc','host/Platform.m','-framework','Foundation','-o',dest,timeout=150)
        cli('codesign','--verify','--strict',dest)
    cli('xcrun','--sdk','macosx','clang','-target','arm64-apple-macos14.0','-fobjc-arc','host/State.m','-framework','CoreGraphics',
        '-framework','Cocoa','-framework','ApplicationServices','-o',WORK/'State',timeout=150)
    device,spec=create()
    try:
        cli('xcrun','simctl','bootstatus',device,'-b',timeout=420)
        # Record the readiness query separately. Some runtimes ship only a
        # subset of the command-line tools. The compiled simulator control is decisive.
        warmup=run('xcrun','simctl','spawn',device,'log','help',timeout=240)
        print('SIMCTL_READY_QUERY',warmup.returncode,flush=True)
        report=dict(simulator=spec,readinessStatus=warmup.returncode,macControl=json.loads(cli(mac)),trials={})
        def save():(OUT/'entry.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
        save()
        for name,path in [('sim',sim),('mac',mac)]+[('Xcode-'+app_version(a),a/'Contents/MacOS/Xcode') for a in apps]:
            result=trial(path,device,name)
            report['trials'][name]=result
            save()
            print('ENTRY_OBSERVED',name,result['exit'],result['timeout'],len(result['reports']),result['messages'][:2],flush=True)
            if name=='sim':
                require(result['control'] and result['control'][0]['target']=='simulator' and result['exit']==0,'simulator command positive control failed')
                require(report['macControl']['target']=='macos' and report['macControl']['system']!=result['control'][0]['system'],'ambiguous OS control')
            if name.startswith('Xcode-') and identify(path):
                print('STOCK_PROCESS_STILL_PRESENT',name,'inspect host and simulator observations separately',flush=True)
                break
        print('ENTRY_EXPERIMENT_COMPLETE',len(report['trials']))
    finally:
        run('xcrun','simctl','shutdown',device)
        run('xcrun','simctl','delete',device)
if __name__=='__main__':main()
