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
    return json.loads(cli('xcrun','simctl','list',*args,'-j'))[args[0]]

def create():
    specs=[s for s in data('devicetypes') if 'iPad Pro' in s['name'] and '(M4)' in s['name']]
    systems=[s for s in data('runtimes') if s['isAvailable'] and '.iOS-' in s['identifier']]
    for system in sorted(systems,key=lambda s:tuple(map(int,s['version'].split('.'))),reverse=True):
        for spec in sorted(specs,key=lambda s:s['name']):
            p=run('xcrun','simctl','create','Orchid clean install '+uuid.uuid4().hex[:6],spec['identifier'],system['identifier'])
            if p.returncode:continue
            return str(uuid.UUID(p.stdout.strip())).upper(),dict(device=spec['name'],platform=system['version'])
    raise RuntimeError('Cannot create a fresh M4 iPad simulator')

def digest(binary):
    return hashlib.sha256(binary.read_bytes()).hexdigest()

def record(command,udid,*args,timeout=90):
    start=time.monotonic()
    p=run('xcrun','simctl',command,udid,*args,timeout=timeout)
    message=(p.stdout+p.stderr).strip().replace(udid,'<sim>').replace(str(Path.cwd()),'<lab>').replace(str(Path.home()),'<home>')
    message=re.sub('[a-fA-F0-9]{8}-(?:[a-fA-F0-9]{4}-){3}[a-fA-F0-9]{12}','<uuid>',message)
    return dict(status=p.returncode,message=message[:3600],seconds=round(time.monotonic()-start,2))

def perform(device,app,identifier):
    require(run('xcrun','simctl','get_app_container',device,identifier,'app').returncode!=0,'unexpected installed application')
    r={'id':identifier,'install':record('install',device,app,timeout=360)}
    r['registered']=run('xcrun','simctl','get_app_container',device,identifier,'app').returncode==0
    if r['install']['status']==0 and r['registered']:
        r['launch']=record('launch',device,identifier)
        if r['launch']['status']==0:
            time.sleep(6)
            data=cli('xcrun','simctl','get_app_container',device,identifier,'data')
            if identifier=='org.localtest.macprobe':
                marker=Path(data)/'Documents/probe.txt'
                r['windowCallback']=marker.is_file() and marker.read_text()=='APPKIT_WINDOW_READY'
            record('terminate',device,identifier)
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
        report['stock']=perform(device,app,ident)
        report['finalSHA256']=digest(exe)
        save()
        require(report['initialSHA256']==report['finalSHA256'],'the host binary changed')
        for r in [report['desktop'],report['stock']]:
            require(r['install']['status']!=124,'install timed out')
            require((r['install']['status']==0)==r['registered'],'registration inconsistent')
    finally:
        run('xcrun','simctl','shutdown',device)
        run('xcrun','simctl','delete',device)

if __name__=='__main__':main()
