"""Contrast a Mac command and an installed iPad simulator app. Only our signed test runs.
The input is fixed and no device executable, signing profile, service, or private API is used.
"""
from pathlib import Path
import os,plistlib,time,json,re,subprocess
from install import run,cli,create,query_container,require,digest
from install_test import install_own
from verify_process import inspect

folder=Path('out')
work=Path('work').resolve()
source=Path('host/ProcessCheck.m')
product='OrchidRuntime'
identifier='org.localtest.orchidruntimetest'

def build(mobile):
    sdk='iphonesimulator' if mobile else 'macosx'
    triple='arm64-apple-ios18.0-simulator' if mobile else 'arm64-apple-macos14.0'
    binary=work/product
    frameworks=['-framework','Foundation']
    if mobile:
        root=work/(product+'.app')
        root.mkdir()
        binary=root/product
        scene={'UIWindowSceneSessionRoleApplication':[dict(UISceneConfigurationName='Main',UISceneDelegateClassName='RuntimeScene')]}
        meta=dict(CFBundleName=product,CFBundleIdentifier=identifier,CFBundleExecutable=product,
                  CFBundleVersion='1',CFBundleShortVersionString='1.0',CFBundlePackageType='APPL',MinimumOSVersion='18.0',
                  CFBundleSupportedPlatforms=['iPhoneSimulator'],LSRequiresIPhoneOS=True,UIDeviceFamily=[2],
                  UILaunchScreen={},UIApplicationSceneManifest=dict(UIApplicationSupportsMultipleScenes=False,
                  UISceneConfigurations=scene))
        (root/'Info.plist').write_bytes(plistlib.dumps(meta))
        frameworks+=['-framework','UIKit']
    cli('xcrun','--sdk',sdk,'clang','-target',triple,'-fobjc-arc','-O1',source,*frameworks,'-o',binary,timeout=210)
    suite=root if mobile else binary
    cli('codesign','--force','--sign','-',suite)
    cli('codesign','--verify','--strict',suite)
    platform='IOSSIMULATOR' if mobile else 'MACOS'
    require(platform in cli('xcrun','vtool','-show-build',binary),'unexpected platform')
    imports=cli('xcrun','nm','-uj',binary).splitlines()
    needed=['_OBJC_CLASS_$_NSXPCConnection','_OBJC_CLASS_$_NSXPCListener','_posix_spawn','_waitpid']
    require(all(x in imports for x in needed),'missing imports')
    return binary,dict(image=digest(binary),sdk=cli('xcrun','--sdk',sdk,'--show-sdk-version'),platform=platform,imports=needed)

def main():
    require(os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and cli('uname','-m')=='arm64','hosted ARM Mac only')
    mac,desktop=build(False)
    app,tablet=build(True)
    result=dict(mac=desktop,sim=tablet,xcode=cli('xcodebuild','-version').splitlines()[0],
                system=cli('sw_vers','-productVersion'),source=digest(source))
    def save():(folder/'process.json').write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
    save()
    with subprocess.Popen([str(mac)],stdout=subprocess.PIPE,stderr=subprocess.PIPE) as job:
        raw,errors=job.communicate(timeout=90)
        require(job.returncode==0,'Mac command did not finish')
        desktop['launchPID']=job.pid
        desktop['metrics']=json.loads(raw)
        print('MAC_RUNTIME',desktop['metrics'],flush=True)
        save()
    device,selected=create()
    try:
        result['device']=selected
        cli('xcrun','simctl','bootstatus',device,'-b',timeout=510)
        install_own(device,app.parent)
        reply=cli('xcrun','simctl','launch',device,identifier,timeout=225)
        match=re.fullmatch(re.escape(identifier)+r': (\d+)',reply)
        require(match,'invalid simulator launch')
        tablet['launchPID']=int(match[1])
        save()
        raw,record=query_container(device,identifier,'data')
        path=Path(raw.stdout.strip()).resolve()
        require(record['status']==0 and device.lower() in str(path).lower(),'unexpected data container')
        data=path/'Documents/metrics.json'
        end=time.monotonic()+150
        while not data.exists() and time.monotonic()<end:time.sleep(1)
        require(data.is_file() and path in data.resolve().parents and data.stat().st_size<5000,'no metrics')
        tablet['metrics']=json.loads(data.read_bytes())
        print('SIMULATOR_RUNTIME',selected,tablet['metrics'],flush=True)
        require(digest(app)==tablet['image'] and digest(mac)==desktop['image'],'different products')
        save()
        inspect(folder)
    finally:
        run('xcrun','simctl','shutdown',device)
        run('xcrun','simctl','delete',device)
if __name__=='__main__':main()
