"""Compare identical AppKit code in six application layouts. Host controls only."""
from pathlib import Path
import hashlib, json, plistlib, shutil, os, sys, time
from install import cli,run,create,digest,require
from stock_entry import trial,OUT,WORK
from verify_launchers import validate,LAYOUTS

def prepare():
    require(os.getenv('RUNNER_ENVIRONMENT')=='github-hosted' and cli('uname','-m')=='arm64','fresh hosted ARM64 Mac required')
    mac=['xcrun','--sdk','macosx','clang','-target','arm64-apple-macos14.0','-fobjc-arc','-framework','AppKit','-framework','Foundation']
    cli(*mac,'host/State.m','-framework','CoreGraphics','-framework','ApplicationServices','-o',WORK/'State',timeout=150)
    launcher=WORK/'OrchidShell'
    cli(*mac,'host/EntryControls.m','-o',launcher,timeout=180)
    library=WORK/'OrchidKit'
    cli(*mac,'-dynamiclib','-install_name','@rpath/OrchidKit.framework/OrchidKit','host/EntryLibrary.m','-o',library,timeout=180)
    nib=WORK/'MainMenu.nib'
    cli('xcrun','ibtool','--errors','--warnings','--compile',nib,'nib/MainMenu.xib',timeout=240)
    require(nib.read_bytes().startswith(b'NIBArchive'),'unexpected nib format')
    commands={}
    for item in LAYOUTS:
        if item=='Loose':
            commands[item]=launcher.resolve()
            continue
        root=WORK/(item+'.app')/'Contents'
        exe=root/'MacOS/OrchidShell'
        exe.parent.mkdir(parents=True)
        shutil.copy2(launcher,exe)
        info=dict(CFBundleIdentifier='org.localtest.launch.'+item.lower(),CFBundleExecutable=exe.name,OrchidFixture=item,
                   CFBundleName='Orchid Shell',CFBundleVersion='1',CFBundleShortVersionString='1.0',
                   CFBundlePackageType='APPL',NSPrincipalClass='NSApplication')
        if item in ('Archive','Library'):
            info['NSMainNibFile']='MainMenu'
            (root/'Resources').mkdir()
            shutil.copy2(nib,root/'Resources/MainMenu.nib')
        if item=='Library':
            info['NSPrincipalClass']='OrchidKitApplication'
            plugin=root/'Frameworks/OrchidKit.framework'/library.name
            plugin.parent.mkdir(parents=True)
            shutil.copy2(library,plugin)
        (root/'Info.plist').write_bytes(plistlib.dumps(info))
        require(digest(exe)==digest(launcher),'launcher bytes differ')
        commands[item]=exe.resolve()
    return commands

def main():
    commands=prepare()
    device,spec=create()
    try:
        cli('xcrun','simctl','bootstatus',device,'-b',timeout=500)
        data=dict(launcher=digest(commands['Loose']),library=digest(WORK/'OrchidKit'),archive=digest(WORK/'MainMenu.nib'),
            host=cli('sw_vers','-productVersion'),device=spec,cases={})
        def save():(OUT/'comparison.json').write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')
        for name,path in commands.items():
            # On a freshly provisioned Mac, loading AppKit the first time
            # can exceed the old timeout. Retain the first status separately.
            mac=run(path,timeout=180)
            attempts=[mac.returncode]
            if mac.returncode==124:
                print('HOST_CONTROL_TIMEOUT',name,flush=True)
                mac=run(path,timeout=185)
                attempts.append(mac.returncode)
            messages=[json.loads(line) for line in mac.stdout.splitlines() if line.startswith('{') and '"target"' in line]
            item=dict(status=mac.returncode,attempts=attempts,host=messages,sha256=digest(path))
            data['cases'][name]=item
            save()
            require(mac.returncode==0 and messages and messages[-1]['stage']=='finished','desktop case failed: '+name)
            observed=trial(path,device,name)
            item['environment']=observed
            save()
            print('CONTROL_LAYOUT',name,mac.returncode,observed['exit'],','.join(m['stage'] for m in observed['control']),
                  len(observed['reports']),flush=True)
        validate(data)
        print('CONTROL_COMPLETE',len(data['cases']))
    finally:
        run('xcrun','simctl','shutdown',device)
        run('xcrun','simctl','delete',device)
if __name__=='__main__':main()
