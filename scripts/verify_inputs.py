"""Verify the two recoverable build inputs against the packed editor and service records."""
from pathlib import Path
import hashlib,json,struct,sys,tempfile,zipfile
HERE=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(HERE/'editor'),str(HERE/'native'),str(HERE/'native/swbuild')]
from studio import receive,REV,PINS
from retag import version,commands
from engine_inspect import read as engine_read,inspect as engine_inspect
from check_ipa import require,inspect as inspect_signature

def sha(raw):return hashlib.sha256(raw).hexdigest()
def read(path):return json.loads(path.read_bytes())

def verify(root):
    inputs=root/'Inputs'
    editor=root/'Evidence/Editor'
    application=root/'IPA/Orchid-resign.ipa'
    run,expected=(editor/'engine-source.txt').read_text(encoding='utf8').split()
    plan,digest=(editor/'service-source.txt').read_text(encoding='utf8').split()
    require(run.isdigit() and plan.isdigit(),'invalid source IDs')
    raw,wrapped=engine_read(inputs/'source-engine.zip')
    require(not wrapped and sha(raw)==expected,'different compiler')
    source=engine_inspect(raw,packaged=False)
    require(source==read(editor/'source-compiler.json')['source-engine.zip'],'different compiler report')
    raw,wrapped=engine_read(application)
    installed=engine_inspect(raw,packaged=wrapped)
    require(wrapped and installed==read(editor/'packaged-compiler.json')[application.name] and
            all(source[k]==installed[k] for k in ['text','textBytes','abi']),'packaged code differs')
    print('INPUT_ENGINE',run,expected,source['text'])
    del raw
    recorded=read(editor/'service-studio.json')
    pins=read(editor/'service-Package.resolved')['pins']
    require(len(pins)==8 and sha(json.dumps(pins,sort_keys=True).encode())==PINS and REV in
            (editor/'service-host.txt').read_text(encoding='utf8'),'changed dependency pins')
    require(recorded['device']['specs']==recorded['sim']['specs'] and len(recorded['device']['specs'])==132,
            'different build rules')
    fingerprints=(editor/'simulator-sha256.txt').read_text(encoding='utf8')
    with tempfile.TemporaryDirectory(prefix='orchid-verify-inputs-') as temp:
        target=Path(temp)/'pair'
        receive(inputs/'studio.tar.gz',digest,target)
        for tag,sdk,platform,kind in [('device','iphoneos','IOS',2),('sim','iphonesimulator','IOSSIMULATOR',7)]:
            info=recorded[tag]
            folder=target/sdk
            binary=(folder/'Frameworks/OrchidPlan.framework/OrchidPlan').read_bytes()
            require(sha(binary)==info['binary'] and len(binary)==info['size'] and
                    info['arch']=='arm64' and info['platform']==platform,'different service')
            require([struct.unpack_from('<III',binary,offset+8) for cmd,offset,size in commands(binary) if cmd==0x32]==
                    [(kind,version('18.0'),version(info['sdk']))],'incorrect service SDK')
            require(sha((folder/'SwiftBuild-Notices.txt').read_bytes())==info['notices'] and
                    {p.relative_to(folder).as_posix():sha(p.read_bytes()) for p in folder.rglob('*.xcspec')}==info['specs'],
                    'different service notices or rules')
            if kind==2:
                require(inspect_signature(binary,False,'OrchidPlan')==({},True,False),'unexpected service signature')
                with zipfile.ZipFile(application) as ipa:
                    require(ipa.read('Payload/Orchid.app/Frameworks/OrchidPlan.framework/OrchidPlan')==binary,
                            'packaged service differs')
            else:
                require(info['binary']+'  work/iphonesimulator/Payload/Orchid.app/Frameworks/OrchidPlan.framework/OrchidPlan'
                        in fingerprints.splitlines(),'different simulator service')
            print('INPUT_SERVICE',plan,tag,info['sdk'],len(binary),info['binary'])
    print('BUILD_INPUTS_PASS',run,plan,digest)
    return run,expected,plan,digest

if __name__=='__main__':
    verify(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else HERE.parent)
