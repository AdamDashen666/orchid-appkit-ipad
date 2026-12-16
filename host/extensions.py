"""Explain Xcode's installer error with our own control bundles. Never modify or copy the IDE."""
from pathlib import Path
import os,hashlib,subprocess,plistlib,sys,json
import shutil
from install import create,cli,run,perform,require
from sdk_types import newest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from windows_replay import text_section

def digest(path):
    return hashlib.sha256(text_section(path.read_bytes())).hexdigest()

def read(plist):return plistlib.loads(plist.read_bytes())
def write(plist,info):plist.write_bytes(plistlib.dumps(info))
def signedKeys(path):
    # Record entitlement names only. No profiles, Apple files, data or values.
    for flag in ('-',':-'):
        r=subprocess.run(['codesign','-d','--entitlements',flag,path],capture_output=True,timeout=25)
        if r.returncode:continue
        raw=r.stdout
        if raw.startswith(b'bplist'):return sorted(plistlib.loads(raw))
        if b'<plist' in raw and b'</plist>' in raw:
            return sorted(plistlib.loads(raw[raw.index(b'<plist'):raw.index(b'</plist>')+8]))
        if not raw:return []
    return None
def inspect(app):
    root=app/'Contents'
    p=read(root/'Info.plist')
    parent=p['CFBundleIdentifier']
    require(parent=='com.apple.dt.Xcode','expected the original Xcode')
    report=dict(version=p['CFBundleShortVersionString'],id=parent,platforms=p.get('CFBundleSupportedPlatforms'),
                entitlements=signedKeys(app),extensions=[],directXPC=[],binary=p['CFBundleExecutable'])
    for folder,pattern,label in [('PlugIns','*.appex','extensions'),('XPCServices','*.xpc','directXPC')]:
        for f in sorted((root/folder).glob(pattern)):
            if f.is_symlink():continue
            plist=next((x for x in (f/'Contents/Info.plist',f/'Info.plist') if x.is_file()),None)
            require(plist,'missing bundle info '+f.name)
            info=read(plist)
            child=info['CFBundleIdentifier']
            row={'name':f.name,'id':child,'matchesParentPrefix':child.startswith(parent+'.'),
                 'platforms':info.get('CFBundleSupportedPlatforms',[]),'extensionPoint':info.get('NSExtension',{}).get('NSExtensionPointIdentifier'),
                 'entitlements':signedKeys(f)}
            report[label].append(row)
    counts={'extensions':len(report['extensions']),'directXPC':len(report['directXPC']),
            'wrongExtensionPrefix':sum(not r['matchesParentPrefix'] for r in report['extensions'])}
    report['totals']=counts
    print('XCODE_EXTENSION_INVENTORY',report['version'],counts,flush=True)
    Path('out',f"extensions-{report['version']}.json").write_text(json.dumps(report,indent=2)+'\n')
def make(folder,valid):
    parent='org.localtest.macprobe'
    path=Path('work')/folder/'MacProbe.app'
    shutil.copytree('work/iphonesimulator/Payload/MacProbe.app',path)
    info=read(path/'Info.plist')
    require(info['CFBundleIdentifier']==parent,'parent identifier')
    plug=path/'PlugIns/Share.appex'
    plug.mkdir(parents=True)
    child=parent+'.Share' if valid else 'org.localtest.Other.Share'
    ext={k:info[k] for k in ('MinimumOSVersion','CFBundleSupportedPlatforms','CFBundleVersion','CFBundleShortVersionString','UIDeviceFamily')}
    ext.update(CFBundleExecutable='Share',CFBundlePackageType='XPC!',CFBundleName='Share',CFBundleDisplayName='Orchid Share',
        CFBundleIdentifier=child,NSExtension=dict(NSExtensionAttributes={'NSExtensionActivationRule':{'NSExtensionActivationSupportsText':True}},
        NSExtensionPointIdentifier='com.apple.share-services',NSExtensionPrincipalClass='OrchidShareControl'))
    write(plug/'Info.plist',ext)
    shutil.copy2('work/Share',plug/'Share')
    cli('codesign','-fs','-',plug)
    cli('codesign','-fs','-',path)
    cli('codesign','--verify','--deep','--strict',path)
    return path,dict(parent=parent,child=child,app=digest(path/'MacProbe'),extension=digest(plug/'Share'),
                     otherMetadata={k:v for k,v in ext.items() if k!='CFBundleIdentifier'})
def test():
    require(os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted','use an isolated hosted Mac')
    current=Path(cli('xcode-select','-p')).resolve().parents[1]
    for app in dict.fromkeys([current,newest()]):inspect(app)
    cli('xcrun','--sdk','iphonesimulator','clang','-target','arm64-apple-ios17.0-simulator','-fobjc-arc',
        '-fapplication-extension','-framework','UIKit','-framework','Foundation','-Wl,-e,_NSExtensionMain',
        'host/Extension.m','-o','work/Share')
    bad,first=make('invalid',False)
    good,second=make('valid',True)
    require({k:v for k,v in first.items() if k!='child'}=={k:v for k,v in second.items() if k!='child'},'unmatched inputs')
    device,record=create()
    def save():Path('out/prefix.json').write_text(json.dumps(record,indent=2)+'\n')
    try:
        cli('xcrun','simctl','bootstatus',device,'-b',timeout=220)
        record['invalid']=dict(package=first,observation=perform(device,bad,first['parent']))
        save()
        mismatch=record['invalid']['observation']['install']
        require(mismatch['status'] not in (0,124) and
                any(label in mismatch['message'] for label in ('identifier prefix','Mismatched bundle IDs.')),
                'different rejection reason')
        # Remove only a possible remnant of our deliberately invalid test bundle on this fresh simulator.
        run('xcrun','simctl','uninstall',device,first['parent'])
        record['fixed']=dict(package=second,observation=perform(device,good,second['parent']))
        save()
        accepted=record['fixed']['observation']
        require(accepted['install']['status']==accepted['launch']['status']==0 and accepted['windowCallback'],'prefix repair failed')
        print('EXTENSION_PREFIX_CONTROL_PASS',record['device'],record['platform'])
    finally:
        run('xcrun','simctl','shutdown',device)
        run('xcrun','simctl','delete',device)
if __name__=='__main__':test()
