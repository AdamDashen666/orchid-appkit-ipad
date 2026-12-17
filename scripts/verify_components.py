"""Compare the editor's optional local report to a trusted original device IPA or test simulator build.
Only reads files locally. A matching report is not proof of device identity, signing or Apple trust.
"""
import argparse,hashlib,json,plistlib,re,sys,zipfile,struct
from pathlib import Path
from retag import commands
from windows_replay import text_section

PARTS=('Orchid','AppKitShim','OrcCC','OrchidPlan')
def require(ok,why):
    if not ok:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def unique(items):
    d={}
    for key,value in items:
        require(key not in d,'duplicate report key')
        d[key]=value
    return d
def load(path):
    require(0<path.stat().st_size<16384,'unexpected report length')
    return json.loads(path.read_bytes().decode('utf8'),object_pairs_hook=unique)
def digest_specs(pairs):
    require(len(pairs)==132,'expected all Swift Build specs')
    rows=''.join(f'{key}\t{pairs[key]}\n' for key in sorted(pairs))
    return dict(count=len(pairs),digest=sha(rows.encode()))
def derive(files,read,target):
    device=target=='device'
    app=plistlib.loads(read('Info.plist'))
    require(app['CFBundleExecutable']=='Orchid' and app['CFBundleSupportedPlatforms']==[
        'iPhoneOS' if device else 'iPhoneSimulator'],'wrong product or platform')
    build=app['CFBundleVersion']
    require(re.fullmatch('[0-9]{1,5}',build) and int(build)>=25,'requires build 25 or later')
    table={}
    whole={}
    for part in PARTS:
        rel=part if part==PARTS[0] else f'Frameworks/{part}.framework/{part}'
        raw=read(rel)
        platforms=[struct.unpack_from('<I',raw,p+8)[0] for kind,p,n in commands(raw) if kind==0x32 and n>=24]
        require(platforms==[2 if device else 7],'invalid platform for '+part)
        section=text_section(raw)
        require(section,'missing instructions for '+part)
        table[part]=dict(ready=True,text=sha(section))
        whole[part]=sha(raw)
    specs={name:sha(read(name)) for name in files if re.fullmatch(r'SwiftBuild_[a-zA-Z0-9_]+\.bundle/.+\.xcspec',name)}
    return dict(schema=1,target=target,build=build,components=table,specs=digest_specs(specs)),whole

def device_reference(ipa):
    with zipfile.ZipFile(ipa) as app:
        root='Payload/Orchid.app/'
        items=app.infolist()
        require(len(items)<5000 and len({i.filename.casefold() for i in items})==len(items) and
                sum(i.file_size for i in items)<1200*1024**2,'invalid reference archive')
        return derive([i.filename[len(root):] for i in items if i.filename.startswith(root)],
                      lambda name:app.read(root+name),'device')
def simulator_reference(folder):
    return derive([p.relative_to(folder).as_posix() for p in folder.rglob('*.xcspec')],
                  lambda name:(folder/name).read_bytes(),'simulator')

def verify(report,reference):
    require(set(report)==set(reference) and type(report['schema']) is int and report['schema']==1,'incorrect schema')
    require(report['target']==reference['target'] and report['build']==reference['build'],'platform or build differs')
    require(set(report['components'])==set(PARTS),'wrong components')
    for part in PARTS:
        actual=report['components'][part]
        require(actual['ready'] is True,part+' unavailable')
        require(actual==reference['components'][part],part+' code or metadata differs')
    require(type(report['specs']['count']) is int and report['specs']==reference['specs'],'different Swift Build rules')
    print('COMPONENT_REPORT_MATCH',report['target'],report['build'],len(PARTS),'components',report['specs']['count'],'specs')

def replay(folder,reference=None):
    ui=(folder/'ui.log').read_text(encoding='utf8')
    require(ui.count('ORCHID_COMPONENTS_PASS')==1,'no on-screen report test')
    metadata=load(folder/'component-reference.json')
    expected=metadata['report']
    require(expected['target']=='simulator' and expected['schema']==1 and set(metadata['hashes'])==set(PARTS),'wrong control')
    refined=int(expected['build'])>=27
    if refined:
        require(ui.count('ORCHID_PULSE_CONSOLE_PASS')==1,'no complete Pulse console check')
    hashes={line.split()[-1].split('/')[-1]:line.split()[0] for line in
            (folder/'simulator-sha256.txt').read_text().splitlines()}
    require(all(v==hashes[k] for k,v in metadata['hashes'].items()),'different simulator build')
    verify(load(folder/'components.json'),expected)
    if reference:
        require(metadata==load(reference/'component-reference.json'),'different reference on repeat')
    elif (folder/'Orchid-resign.ipa').is_file():
        ipa=folder/'Orchid-resign.ipa'
        device,_=device_reference(ipa)
        require(device['build']==expected['build'] and device['specs']==expected['specs'] and
            device['components']['Orchid']==expected['components']['Orchid'],'device rules or main program differs')
        checks=20 if refined else 10
        require((folder/'console-tests.txt').read_text().strip()==f'CONSOLE_DIAGNOSTICS_PASS {checks}','no diagnostic controls')
    else:
        require((folder/'identity.log').is_file(),'missing primary editor or independent repeat')
    print('COMPONENT_REPLAY_PASS',folder.name)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('report',type=Path)
    source=p.add_mutually_exclusive_group(required=True)
    source.add_argument('--ipa',type=Path,help='Original Orchid-resign.ipa for comparison to a device report')
    source.add_argument('--simulator',type=Path,help='Internal test only, simulator .app directory')
    p.add_argument('--reference',type=Path,help='Internal test only, save simulator metadata')
    args=p.parse_args()
    try:
        expected,hashes=device_reference(args.ipa) if args.ipa else simulator_reference(args.simulator)
        verify(load(args.report),expected)
        if args.reference:
            require(args.simulator is not None,'simulator reference required')
            with args.reference.open('x',encoding='utf8') as stream:
                json.dump(dict(report=expected,hashes=hashes),stream,sort_keys=True,indent=2)
    except (OSError,RuntimeError,TypeError,ValueError,IndexError,KeyError,zipfile.BadZipFile,struct.error) as e:
        sys.exit('Component check failed: '+str(e))
