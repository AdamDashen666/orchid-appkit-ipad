"""Run an unmodified executable via the hosted Mac's simctl spawn diagnostic.
This is separate from App installation. A Mac process is not an iPad launch.
No custom loader, injected code, entitlements, system changes, or Apple binary output.
"""
from pathlib import Path
import subprocess,os,re,time,json,plistlib,shutil
from install import cli,run,create,require,digest
from sdk_types import newest,app_version

OUT=Path('out')
WORK=Path('work')
LOGS=Path.home()/'Library/Logs/DiagnosticReports'
AREAS={'HIServices','HIToolbox','CoreServices','AE','ApplicationServices','CarbonCore','OSServices',
       'CoreGraphics','AppKit','SkyLight','XPC','CoreFoundation','Foundation','libsystem_notify.dylib',
       'libsystem_trace.dylib','libsystem_c.dylib','libxpc.dylib','libdispatch.dylib','libobjc.A.dylib',
       'libsystem_secinit.dylib','LaunchServices','CoreServicesInternal','CoreServicesUIAgent','CoreDisplay',
       'CoreText','Accessibility','AXCoreUtilities','RunningBoardServices','SystemConfiguration',
       'TextInputSources','MenuBarExtra','TextInputCore','TCC','UniformTypeIdentifiers','CoreUI',
       'libsystem_platform.dylib','libsystem_kernel.dylib','libsystem_pthread.dylib','libsystem_darwin.dylib'}
TAGS=('NSMenu','NSApplication','sharedApplication','assert','abort','precondition','checkin','register',
      'launchservices','connection','endpoint','connectionid','display','server','xpc','activity','appleevent',
      'menu','bootstrap','process','initialize','workspace','applicationmain','notification','copycurrent',
      'textinput','carbon','dispatch_once','bundle','eventqueue','machport','synchronous','cgs','cgwindow')

def safe(s):
    s=s.replace(str(Path.cwd()),'<lab>').replace(str(Path.home()),'<home>')
    s=re.sub(r'[a-fA-F0-9]{8}-(?:[a-fA-F0-9]{4}-){3}[a-fA-F0-9]{12}','<uuid>',s)
    return s[:520]

def diagnostic(s):
    words=('not loaded','no such file','error','unsupported','platform','architecture','missing','signal','spawn','denied','invalid',
        'reason:','dyld','symbol not found','incompatible','abort','killed','exit code','failed','terminate','not permitted')
    return [safe(line) for line in s.splitlines() if any(w in line.lower() for w in words)][:9]

def frame_summary(d):
    # Report library names, OS source and a short list of SDK entry points only.
    # Do not export crash files, paths, addresses or arbitrary symbols.
    libs=d.get('usedImages',[])
    names={'Xcode','OrchidWindowControl','AppKit','CoreFoundation','CoreGraphics','Foundation','IDEKit','DVTFoundation',
           'HIToolbox','SkyLight','WindowServer','ServiceManagement','ApplicationServices','UIKitCore','dyld','dyld_sim',
           'libsystem_c.dylib','libsystem_kernel.dylib','libdispatch.dylib','libobjc.A.dylib','libsystem_pthread.dylib',
           'libsystem_trace.dylib','libsystem_platform.dylib','libxpc.dylib','libsystem_darwin.dylib'}
    def group(frame):
        n=frame.get('imageIndex')
        if not isinstance(n,int) or n<0 or n>=len(libs):return 'unknown'
        image=libs[n]
        name=image.get('name')
        if name not in names|AREAS|{'OrchidWindowControl','OrchidPolicy'}:return 'other'
        if '.simruntime/' in (image.get('path') or ''):return 'sim/'+name
        if (image.get('path') or '').startswith('/System/Library/'):return 'mac/'+name
        return name
    threads=d.get('threads',[])
    i=d.get('faultingThread')
    if not isinstance(i,int) or not 0<=i<len(threads):return {}
    frames=threads[i].get('frames',[])[:64]
    last=d.get('lastExceptionBacktrace',[])[:64]
    # Compare high-level system frames, excluding addresses, paths, proprietary
    # IDE symbols and complete diagnostic text.
    callsites=[]
    for frame in frames:
        name=group(frame)
        if name.split('/')[-1] not in AREAS:continue
        sym=(frame.get('symbol') or '').lower()
        callsites.append(dict(image=name,tags=[tag for tag in TAGS if tag.lower() in sym]))
    methods=set()
    for frame in frames+last:
        for marker in ['NSApplicationMain','sharedApplication','finishLaunching','NSWindow','NSApplication','dispatch_assert_queue',
                       'abort','assert_rtn','objc_exception_throw','xpc_connection','CGSMainConnectionID','NSAssertionHandler',
                       'CFRunLoopRun','__exceptionPreprocess','pthread_kill','NSWorkspace','NSXPCConnection','NSMenu']:
            if marker in (frame.get('symbol') or ''):methods.add(marker)
    return dict(triggered=[group(f) for f in frames],lastException=[group(f) for f in last],systemFrames=callsites,
                api=sorted(methods),source=sorted({group(dict(imageIndex=k)) for k in range(len(libs)) if libs[k].get('name') in {'AppKit','Foundation','IDEKit','CoreFoundation','UIKitCore','Xcode','dyld_sim'}}))

def crashes(exe,start,root=LOGS):
    reports=[]
    if not root.is_dir():return reports
    for p in root.glob(exe.name+'*.ips'):
        try:
            if p.stat().st_mtime<start-1 or p.stat().st_size>32000000:continue
            d=json.loads(p.read_text().split('\n',1)[1])
            if d.get('procName')!=exe.name or not d.get('pid'):continue
            if d.get('procPath') and Path(d['procPath']).resolve()!=exe.resolve() and exe.name!='LinkPanel':continue
            term=d.get('termination',{})
            images={r.get('name') for r in d.get('usedImages',[])}
            reports.append(dict(pid=d['pid'],code=term.get('code'),namespace=term.get('namespace'),
                exception=d.get('exception',{}).get('type'),platform=d.get('platform'),
                frames=frame_summary(d),
                origin='user' if root==LOGS else 'simulator' if 'CoreSimulator' in str(root) else 'system',
                causeMarkers=sorted({k for k in ['NSInternalInconsistencyException','NSInvalidArgumentException',
                    'application requires','failed to connect','display','window server','assertion failed','not permitted','unsupported',
                    'NSApplication','NSXPCConnection','bootstrap','CoreSimulator','library not loaded','incompatible platform',
                    'failed to load','could not load','missing framework','dispatch_assert_queue','sandbox','SIGABRT','dyld_sim']
                    if k.lower() in str(d.get('asi',{})).lower()}),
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

def os_messages(pids,device,process='Xcode'):
    # Accept only metadata and a small set of diagnostic categories from this
    # test's own processes. Never copy complete log lines to the artifact.
    if not pids:return {}
    result={}
    for key,cmd in [('host',['/usr/bin/log']),('sim',['xcrun','simctl','spawn',device,'log'])]:
        require(process in ('Xcode','OrchidPolicy'),'unknown diagnostic owner')
        predicate='process == "'+process+'" AND ('+' OR '.join('processIdentifier == '+str(i) for i in sorted(pids))+')'
        stream=run(*cmd,'show','--last','3m','--style','ndjson','--predicate',predicate,timeout=100)
        events=[]
        tags=set()
        code=set()
        kinds=set()
        assertions=[]
        for ln in stream.stdout.splitlines():
            if not ln.startswith('{'):continue
            try:row=json.loads(ln)
            except ValueError:continue
            if row.get('processID') not in pids:continue
            events.append(row.get('processID'))
            lib=row.get('senderImagePath') or ''
            name=Path(lib).name
            if name in ('AppKit','UIKitCore','CoreFoundation','Foundation','IDEKit','DVTFoundation','Xcode','SkyLight','dyld_sim','CoreGraphics'):
                code.add(name)
                if '.simruntime/' in lib:kinds.add('simulator')
                elif lib.startswith('/System/Library/'):kinds.add('hostSystem')
            msg=(row.get('eventMessage') or '').lower()
            if 'assertion' in msg and len(assertions)<8:
                assertions.append(dict(pid=row['processID'],sender=name if name in AREAS else 'other',
                           markers=sorted(tag for tag in TAGS if tag.lower() in msg),
                           images=sorted(n for n in AREAS if n.lower() in msg)))
            # Keep only allow-listed diagnostic categories, never whole log lines.
            for tag in ('xpc','ipc','bundle','entitlement','device','environment','simulator','macos','dyld',
                'architecture','system library','launchservices','runtime','code sign','application support','plug-in',
                'code signature','requires','incompatible','processinfo','assert','crash','precondition','exception',
                'sdk','platform','xcode','dvt','debugging','index','swbuild','xcbuild','appkit','dispatch',
                'could not connect','failed to connect','cannot connect','invalid connection','window server','windowserver',
                'bootstrap','failed to load','principal class','exception','invalid argument','assertion','not permitted','sandbox','terminated'):
                if tag in msg:tags.add(tag)
        result[key]=dict(status=stream.returncode,events=len(events),tags=sorted(tags),images=sorted(code),locations=sorted(kinds),assertions=assertions)
    return result

def sample(exe):
    data=[]
    for pid in identify(exe):
        # Observe open code images only for an exact path-matched process.
        # Report neither open data files nor user paths or any memory contents.
        libs=run('/usr/sbin/lsof','-nP','-a','-p',str(pid),'-d','txt','-Fn',timeout=4)
        names=set()
        for line in libs.stdout.splitlines():
            if not line.startswith('n/'):continue
            leaf=Path(line[1:]).name
            if leaf in ('AppKit','CoreFoundation','Foundation','IDEKit','DVTFoundation','UIKitCore','Xcode','dyld_sim'):
                names.add(('sim/' if '.simruntime/' in line else 'system/' if line.startswith('n/System/Library/') else 'app/')+leaf)
        r=run(WORK/'State',str(pid),timeout=6)
        record={'pid':pid,'observer':r.returncode,'images':sorted(names),'imageProbe':libs.returncode}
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
        # A launch that exits between the one and two second marks can be
        # missed. Sample more closely during startup as well as after a cold boot.
        for sec in (0.30,0.55,0.80,1.05,1.30,1.55,1.85,2.15,2.5,3,3.5,4,5,6,7,9,11,14,18,25,32,55,90,140,215):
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
    reports=[]
    messages={}
    if proc.returncode!=0:
        dirs=[LOGS,Path('/Library/Logs/DiagnosticReports'),Path.home()/'Library/Developer/CoreSimulator/Devices'/device/'data/Library/Logs/CrashReporter']
        # Reports can be delayed, especially on the first launch.
        for wait in (2,4,8,12,16,24):
            time.sleep(wait)
            reports=[r for root in dirs for r in crashes(exe,start,root)]
            if reports:break
        if key.startswith('Xcode-'):
            pids={it['pid'] for e in events for it in e['observer']}
            pids.update(s['pid'] for s in reports)
            messages=os_messages(pids,device)
    after=digest(exe)
    require(before==after,'executable hash changed')
    return dict(sha256=before,finalSHA256=after,exit=proc.returncode,timeout=expired,
        messages=diagnostic(text),control=rows,observations=events,reports=reports,systemLog=messages)

def policy_controls(device,spec):
    """Vary only paths and documented Launch Services keys on a lab-owned Mac app."""
    base=(WORK/'policy').resolve()
    base.mkdir()
    raw=base/'OrchidPolicy'
    cli('xcrun','--sdk','macosx','clang','-target','arm64-apple-macos14.0','-fobjc-arc',
        'host/PackageControl.m','-framework','AppKit','-framework','Foundation','-o',raw,timeout=210)
    version=digest(raw)
    data=dict(simulator=spec,launcher=version,cases=[])
    def save():(OUT/'policy.json').write_text(json.dumps(data,indent=2)+'\n')
    rows=[
        ('Loose',None,None),('Deep','Layer/Other/Bin',None),
        ('Flat','Studio.app',None),('Contents','Studio/Contents/MacOS',None),
        ('Normal','Studio.app/Contents/MacOS',{}),
        ('Agent','Studio.app/Contents/MacOS',{'LSUIElement':True}),
        ('Background','Studio.app/Contents/MacOS',{'LSBackgroundOnly':True}),
        ('Repeat','Studio.app/Contents/MacOS',{}),('DeepAgain','Layer/Other/Bin',None)]
    for name,layout,keys in rows:
        exe=raw
        if layout:
            folder=base/name/layout
            folder.mkdir(parents=True)
            exe=folder/raw.name
            shutil.copy2(raw,exe)
            if keys is not None:
                info=dict(CFBundleExecutable=raw.name,CFBundlePackageType='APPL',CFBundleName='OrchidPolicy',
                    CFBundleIdentifier='org.localtest.orchid.policy',CFBundleVersion='1',
                    CFBundleShortVersionString='1.0',NSPrincipalClass='NSApplication',**keys)
                (folder.parent/'Info.plist').write_bytes(plistlib.dumps(info))
        require(digest(exe)==version and not identify(exe),'control input differs')
        row=dict(name=name,path=layout,keys=keys,before=version)
        data['cases'].append(row)
        for mode,cmd in [('direct',[exe]),('spawn',['xcrun','simctl','spawn',device,exe])]:
            start=time.time()
            p=run(*cmd,timeout=140)
            steps=[json.loads(s) for s in p.stdout.splitlines() if s.startswith('{') and '"stage"' in s]
            pids={s['pid'] for s in steps}
            sample=dict(steps=steps,exit=p.returncode,signal6='signal 6' in p.stderr.lower() or p.returncode==-6)
            row[mode]=sample
            if p.returncode and pids:
                for delay in (2,3,6):
                    time.sleep(delay)
                    records=[r for r in crashes(exe,start) if r['pid'] in pids]
                    if records:break
                sample['reports']=records
                sample['systemLog']=os_messages(pids,device,raw.name)
            print('POLICY_TRIAL',name,mode,p.returncode,[s['stage'] for s in steps],flush=True)
            save()
            require(p.returncode!=124 and len(pids)==1,'missing own app observation')
        row['after']=digest(exe)
        save()
        require(row['after']==version,'control executable changed')
    print('POLICY_COMPLETE',len(rows),flush=True)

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
    compare=os.environ.get('ORCHID_DESKTOP_CONTROL')=='1'
    window=WORK/'OrchidWindowControl'
    if compare:
        cli('xcrun','--sdk','macosx','clang','-target','arm64-apple-macos14.0','-fobjc-arc','host/WindowControl.m',
            '-framework','AppKit','-framework','Foundation','-o',window,timeout=150)
        cli('codesign','--verify','--strict',window)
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
        cases=[('sim',sim),('mac',mac)]
        if compare:
            # This is a short-lived, lab-authored window only. Preserve
            # partial stage markers if the hosted Mac's GUI is still warming.
            control=run(window,timeout=190)
            if control.returncode==124:
                print('WINDOW_CONTROL_COLD_TIMEOUT',flush=True)
                require(not identify(window),'control still present')
                control=run(window,timeout=140)
            require(control.returncode==0,'macOS window unavailable '+str(control.returncode))
            outcomes=control.stdout
            report['macWindowControl']=[json.loads(line) for line in outcomes.splitlines() if line.startswith('{')]
            save()
            require(report['macWindowControl'][-1]['stage']=='finished' and report['macWindowControl'][-1]['visible'],'Mac window control failed')
            cases.append(('window',window))
        for name,path in cases+[('Xcode-'+app_version(a),a/'Contents/MacOS/Xcode') for a in apps]:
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
        if os.getenv('ORCHID_POLICY')=='1':
            policy_controls(device,spec)
    finally:
        run('xcrun','simctl','shutdown',device)
        run('xcrun','simctl','delete',device)
if __name__=='__main__':main()
