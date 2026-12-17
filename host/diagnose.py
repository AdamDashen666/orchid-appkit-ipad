"""Host-only control. Launch a stock Xcode on a disposable Mac and observe the test project."""
import json,os,plistlib,subprocess,sys,time
from pathlib import Path

def run(*cmd,timeout=15):
    try:return subprocess.run([str(x) for x in cmd],capture_output=True,timeout=timeout,text=True,errors='replace')
    except subprocess.TimeoutExpired:return subprocess.CompletedProcess(cmd,124,'','Timed out')
def reply(*args):
    result=run(*args)
    return dict(status=result.returncode,info=(result.stdout+result.stderr).strip()[:600])
def screen(pid):
    r=run('work/state',pid)
    if r.returncode:raise RuntimeError('state failure '+r.stderr[:400])
    return json.loads(r.stdout)
def projects(project):
    data=Path.home()/'Library/Developer/Xcode/DerivedData'
    matches=[x for x in data.glob('TrailStats-*') if x.is_dir()]
    return dict(derived=len(matches),index=any((x/'Index.noindex').is_dir() for x in matches),
                workspace=(project/'project.xcworkspace/contents.xcworkspacedata').exists(),
                state=any(project.rglob('*.xcuserstate')),preferences=any(project.rglob('*.xcsettings')))
def peek(app,project):
    observations=[]
    for pid in run('pgrep','-x','Xcode').stdout.split():
        lines=run('lsof','-n','-P','-p',pid,'-Fn').stdout.splitlines()
        paths=[k[1:] for k in lines if k.startswith('n')]
        if str(app/'Contents/MacOS/Xcode') not in paths:continue
        ram=run('ps','-p',pid,'-o','rss=').stdout.strip()
        windows=screen(pid)
        windows.update(rssKiB=int(ram) if ram.isdigit() else None,
            mainOpen=any(p==str(project.parent/'main.swift') for p in paths),
            projectOpen=any(p.startswith(str(project)) for p in paths),
            derivedOpen=any('/DerivedData/TrailStats-' in p for p in paths),
            mapped={n:any('/'+n+'.framework/' in p for p in paths) for n in ('IDEKit','IDEFoundation','DVTKit','SourceEditor','IDESourceEditor','AppKit')})
        observations.append(windows)
    return observations

def main():
    app=Path(os.environ.get('DEVELOPER_DIR') or run('xcode-select','-p').stdout.strip()).resolve().parents[1]
    project=Path('work/TrailStats/TrailStats.xcodeproj').resolve()
    source=project.parent/'main.swift'
    assert (project/'project.pbxproj').is_file() and source.is_file()
    info=plistlib.loads((app/'Contents/Info.plist').read_bytes())
    details={'app':app.name,'version':info['CFBundleShortVersionString'],'control':screen(0),
             'checkFirstLaunch':reply('xcodebuild','-checkFirstLaunchStatus'),
             'initial':projects(project),'samples':[]}
    print('CONTROL_AND_PREREQUISITES',details,flush=True)
    activity=None
    if os.getenv('ORCHID_GUI_USAGE')=='true':
        from mac_usage import Activity
        activity=Activity(app)
    def save():
        Path('out/ide.json').write_text(json.dumps(details,indent=2))
    details['open']=reply('open','-a',app,project)
    checkpoint=time.monotonic()
    actions=[]
    details['startup']=actions
    from verify import markers
    plan=[('xed',('main',2),('xcrun','xed','--project',project,'--line','2',source)),
          ('distance',('distance',2),('xcrun','xed','--project',project,'--line','2',project.parent/'Support/Distance.swift')),
          ('source',('main',1),('open','-a',app,source))]
    requested=None
    for sec in (4,6,8,10,12,14,16,18,20,22,24,26,28,*range(32,177,3)):
        time.sleep(max(0,checkpoint+sec-time.monotonic()))
        if sec>=32 and plan and requested is None:
            stage,expected,command=plan[0]
            details[stage]=reply(*command)
            print('EDITOR_REQUEST',stage,details[stage],flush=True)
            requested=time.monotonic()
        state=dict(second=round(time.monotonic()-checkpoint,1),apps=peek(app,project),disk=projects(project))
        details['samples'].append(state)
        print('SAMPLE',state,flush=True)
        if os.environ.get('GITHUB_ACTIONS')=='true' and len(state['apps'])==1 and sec<32:
            pids=run('pgrep','-x','Xcode').stdout.split()
            if len(pids)==1:
                done={e['action'] for e in actions if e['result']==0}
                mode='components'
                if 'Press Continue' in done:mode='deny'
                if 'Select Never' in done:mode='verify'
                if 'Confirm Never' in done:mode='observe'
                result=run('work/options',pids[0],mode)
                if result.returncode==0:
                    step=json.loads(result.stdout)
                    print('OPTIONAL_COMPONENTS',step,flush=True)
                    actions.append(step)
                    if step['result']==0:time.sleep(1)
        save()
        if requested is not None and len(state['apps'])==1 and expected in markers(state['apps'][0]):
            if activity:activity.take(stage,state['second'])
            plan.pop(0)
            print('EDITOR_OBSERVED',stage,expected,flush=True)
            requested=None
            if not plan and all(state['disk'][k] for k in ('index','workspace','state')):break
        if not plan and all(state['disk'][k] for k in ('index','workspace','state')):break
        if requested is not None and time.monotonic()-requested>58:break
    if plan:raise RuntimeError('Unconfirmed editor position: '+str(plan[0][:2]))
    if os.environ.get("ORCHID_IDE_BUILD")=="1":
        from build import observe
        details["guiBuild"]=observe(activity.tick if activity else None)
        print("GUI_BUILD",details["guiBuild"],flush=True)
        save()
        if activity:activity.take('build',round(time.monotonic()-checkpoint,1))
    # Run the CLI only after observing the GUI. Do not attribute its results to the GUI.
    build=run('xcodebuild','-project',project,'-scheme','TrailStats','-configuration','Release',
              '-derivedDataPath','work/HostBuild','-destination','platform=macOS,arch=arm64',
              'CODE_SIGNING_ALLOWED=NO','build',timeout=100)
    Path('out/cli.log').write_text(build.stdout+build.stderr)
    details['cli']={'status':build.returncode}
    if not build.returncode:
        details['cli']['result']=reply('work/HostBuild/Build/Products/Release/TrailStats')
    save()
    print('CLI',details['cli'],flush=True)
    if activity:activity.finish()
    assert details['open']['status']==0 and any(s['apps'] for s in details['samples'])
    assert details['cli'].get('result',{}).get('info')=='Total: 42 km'
if __name__=='__main__':main()
