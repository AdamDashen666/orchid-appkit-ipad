"""Use only Apple's normal install/launch commands on a fresh simulator of a hosted Mac.
No bundle edits, file-system injection, private APIs or developer credentials.
"""
from pathlib import Path
import hashlib,json,os,plistlib,re,shutil,subprocess,time,uuid

def require(ok,why):
    if not ok:raise RuntimeError(why)

def run(*args,timeout=60):
    try:return subprocess.run(list(map(str,args)),capture_output=True,text=True,errors='replace',timeout=timeout)
    except subprocess.TimeoutExpired:return subprocess.CompletedProcess(args,124,'','Timed out')

def cli(*args,timeout=60):
    res=run(*args,timeout=timeout)
    if res.returncode:raise RuntimeError(f'{args[0]}: {res.stderr[:500]}')
    return res.stdout.strip()

def data(*args):
    # First launch of CoreSimulator on a newly provisioned host can take over
    # a minute. Retrying the read-only list operation cannot duplicate devices.
    for attempt,limit in enumerate((120,210)):
        result=run('xcrun','simctl','list',*args,'-j',timeout=limit)
        if result.returncode==0:
            data=json.loads(result.stdout)[args[0]]
            require(isinstance(data,list),'unrecognized device listing')
            return data
        print('SIM_LIST_FAILED',args[0],attempt+1,result.returncode,result.stderr[:160],flush=True)
    raise RuntimeError('no usable CoreSimulator inventory')

def create():
    specs=[s for s in data('devicetypes') if 'iPad Pro' in s['name'] and '(M4)' in s['name']]
    systems=[s for s in data('runtimes') if s['isAvailable'] and '.iOS-' in s['identifier']]
    for system in sorted(systems,key=lambda s:tuple(map(int,s['version'].split('.'))),reverse=True):
        for spec in sorted(specs,key=lambda s:s['name']):
            p=run('xcrun','simctl','create','Orchid clean install '+uuid.uuid4().hex[:6],spec['identifier'],system['identifier'],timeout=160)
            if p.returncode:continue
            return str(uuid.UUID(p.stdout.strip())).upper(),dict(device=spec['name'],platform=system['version'])
    raise RuntimeError('Cannot create a fresh M4 iPad simulator')

def digest(binary):
    return hashlib.sha256(binary.read_bytes()).hexdigest()

def record(command,udid,*args,timeout=90,flags=()):
    start=time.monotonic()
    p=run('xcrun','simctl',command,*flags,udid,*args,timeout=timeout)
    message=(p.stdout+p.stderr).strip().replace(udid,'<sim>').replace(str(Path.cwd()),'<lab>').replace(str(Path.home()),'<home>')
    message=re.sub('[a-fA-F0-9]{8}-(?:[a-fA-F0-9]{4}-){3}[a-fA-F0-9]{12}','<uuid>',message)
    return dict(status=p.returncode,message=message[:3600],seconds=round(time.monotonic()-start,2))

def query_container(device,identifier,kind):
    # Read-only queries can stall immediately after a boot. Retry a timeout,
    # while preserving non-existent containers as actual negative observations.
    start=time.monotonic()
    for attempt,seconds in enumerate((100,220)):
        raw=run('xcrun','simctl','get_app_container',device,identifier,kind,timeout=seconds)
        if raw.returncode!=124:break
        print('READ_CONTAINER_TIMEOUT',kind,attempt+1,flush=True)
    msg=(raw.stdout+raw.stderr).strip().replace(device,'<sim>').replace(str(Path.home()),'<home>')
    msg=re.sub('[a-fA-F0-9]{8}-(?:[a-fA-F0-9]{4}-){3}[a-fA-F0-9]{12}','<uuid>',msg)
    return raw,dict(status=raw.returncode,message=msg[:3600],seconds=round(time.monotonic()-start,2),queries=attempt+1)

def container(device,identifier,entry):
    raw,path=query_container(device,identifier,'app')
    where=Path(raw.stdout.strip()) if raw.returncode==0 and raw.stdout.strip() else None
    # A placeholder may exist even after an extension failed validation.
    inside=where and where.is_absolute() and device.lower() in str(where).lower() and where.is_dir()
    path.update(directory=bool(inside),rootExecutable=bool(inside and (where/entry).is_file()),
                desktopExecutable=bool(inside and (where/'Contents/MacOS'/entry).is_file()))
    return path

def perform(device,app,identifier,entry='MacProbe'):
    before,_=query_container(device,identifier,'app')
    require(before.returncode not in (0,124),'unexpected installed application or failed preflight')
    r={'id':identifier,'install':record('install',device,app,timeout=810)}
    r['beforeLaunch']=container(device,identifier,entry)
    print('INSTALL_RETURN',r,flush=True)
    stderr=Path('work',identifier+'.stderr').resolve()
    r['launch']=record('launch',device,identifier,timeout=270,flags=('--stderr='+str(stderr),))
    require('--stderr=' not in r['launch']['message'],'simctl interpreted an option as a bundle identifier')
    pattern=re.search(re.escape(identifier)+r':\s+(\d+)',r['launch']['message'])
    pid=pattern[1] if pattern else None
    r['observations']=[]
    for interval in [1,5,6]:
        time.sleep(interval)
        sample={'afterSeconds':sum([s['delta'] for s in r['observations']])+interval,'delta':interval}
        if pid:
            status=run('ps','-p',pid,'-o','comm=')
            sample['processNamed']=status.returncode==0 and Path(status.stdout.strip()).name==entry
        r['observations'].append(sample)
        if not pid:break
    r['afterLaunch']=container(device,identifier,entry)
    if entry=='MacProbe':
        data,_=query_container(device,identifier,'data')
        marker=Path(data.stdout.strip())/'Documents/probe.txt'
        r['windowCallback']=bool(data.returncode==0 and marker.is_absolute() and device.lower() in str(marker).lower()
                                 and marker.is_file() and marker.read_text()=='APPKIT_WINDOW_READY')
    if stderr.is_file():
        text=stderr.read_bytes()[:32768].decode('utf-8','replace')
        def summarize(line):
            line=line.replace(str(Path.home()),'<home>').replace(device,'<sim>')
            line=re.sub('[a-fA-F0-9]{8}-(?:[a-fA-F0-9]{4}-){3}[a-fA-F0-9]{12}','<uuid>',line)
            return line[:1250]
        r['dyld']=[summarize(s) for s in text.splitlines()
                   if any(k in s for k in ('Library not loaded','Reason:','incompatible','Symbol not found','platform','APPKIT_WINDOW_READY'))][:6]
    if pid:r['terminate']=record('terminate',device,identifier,timeout=140)
    require(r['launch']['status']!=0 or pid is not None,'unidentified process')
    print('INSTALL_RESULT',r,flush=True)
    return r

def main():
    require(os.getenv('GITHUB_ACTIONS')=='true' and os.getenv('RUNNER_ENVIRONMENT')=='github-hosted','Only for a disposable hosted Mac')
    app=Path(os.environ.get('DEVELOPER_DIR') or cli('xcode-select','-p')).resolve().parents[1]
    exe=app/'Contents/MacOS/Xcode'
    info=plistlib.loads((app/'Contents/Info.plist').read_bytes())
    ident=info['CFBundleIdentifier']
    require(ident=='com.apple.dt.Xcode' and exe.is_file() and app.parent==Path('/Applications'),'unexpected Xcode location')
    report=dict(version=info['CFBundleShortVersionString'],platforms=info.get('CFBundleSupportedPlatforms',[]),
                principalClass=info.get('NSPrincipalClass'),mainNib=info.get('NSMainNibFile'),bundle=app.name,
                initialSHA256=digest(exe),archs=cli('lipo','-archs',exe).split(),
                freeGiB=shutil.disk_usage('.').free//(1024**3))
    require('arm64' in report['archs'] and report['freeGiB']>=30,'insufficient resources')
    fallback=Path('work/Unconverted.app/Contents')
    target=fallback/'MacOS/MacProbe'
    target.parent.mkdir(parents=True)
    shutil.copy2('work/iphonesimulator/MacProbe-mac',target)
    key='org.localtest.unconverted'
    (fallback/'Info.plist').write_bytes(plistlib.dumps(dict(CFBundleIdentifier=key,CFBundleName='MacProbe',CFBundleExecutable='MacProbe',
        CFBundlePackageType='APPL',CFBundleVersion='1',CFBundleShortVersionString='1.0',LSMinimumSystemVersion='14.0',CFBundleSupportedPlatforms=['MacOSX'])))
    cli('codesign','--force','--sign','-',fallback.parent)
    cli('codesign','--verify','--strict',fallback.parent)
    device,spec=create()
    report.update(spec)
    def save():Path('out/installs.json').write_text(json.dumps(report,indent=2)+'\n')
    try:
        cli('xcrun','simctl','bootstatus',device,'-b',timeout=200)
        report['probe']=perform(device,Path('work/iphonesimulator/Payload/MacProbe.app'),'org.localtest.macprobe')
        save()
        require(report['probe'].get('windowCallback'),'positive control did not display the AppKit window')
        report['desktop']=perform(device,fallback.parent,key)
        save()
        report['stock']=perform(device,app,ident,'Xcode')
        report['finalSHA256']=digest(exe)
        save()
        require(report['initialSHA256']==report['finalSHA256'],'the host binary changed')
        for r in [report['desktop'],report['stock']]:
            require(124 not in (r['install']['status'],r['launch']['status']),'install or launch timed out')
            if r['install']['status']==0:
                require(r['beforeLaunch']['status']==0,'install returned success but no application container')
            elif r['launch']['status']==0:
                print('INVESTIGATE_LAUNCH_AFTER_FAILURE',r['id'],r['observations'])
    finally:
        run('xcrun','simctl','shutdown',device)
        run('xcrun','simctl','delete',device)

if __name__=='__main__':main()
