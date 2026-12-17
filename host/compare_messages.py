"""Fixed public Objective-C metadata comparison, with string coincidences recorded separately.
No method dispatch. No application modifications or call-site reconstruction.
"""
from pathlib import Path
import os,json,tarfile
from install import require,run,cli,create,digest
from sdk_types import newest,app_version
from studio_link import extract
from verify_messages import PLAN,requests,compare,summary,spelling

WORK=Path('work').resolve()
OUT=Path('out')
def main():
    require(os.getenv('RUNNER_ENVIRONMENT')=='github-hosted' and cli('uname','-m')=='arm64','fresh ARM Mac only')
    run_id=os.environ['EDITOR_RUN']
    require(run_id.isdigit(),'missing release ID')
    archive=WORK/'simulator-only.tar'
    target,metadata=extract('iphonesimulator',archive,os.environ['TAR_DIGEST'])
    cli('codesign','--verify','--strict',target.parent)
    with tarfile.open(archive,'r:') as tar:
        selected=[m for m in tar if m.name=='work/iphonesimulator/Payload/Orchid.app/Orchid']
        require(len(selected)==1 and selected[0].isfile() and 0<selected[0].size<50000000,'invalid client')
        client=spelling(tar.extractfile(selected[0]).read())
    app=newest()
    os.environ['DEVELOPER_DIR']=str(app/'Contents/Developer')
    root=app/'Contents'
    images={'Xcode':root/'MacOS/Xcode','IDEKit':root/'Frameworks/IDEKit.framework/IDEKit'}
    require(app.parent==Path('/Applications') and all(root in f.resolve().parents for f in images.values()),'unexpected app')
    report=dict(version=app_version(app),plan=digest(PLAN),editorRun=run_id,tar=metadata['archive'],image=metadata['framework'],
                sections={k:spelling(p.read_bytes()) for k,p in images.items()})
    report['sections']['Orchid']=client
    print('MESSAGE_INPUT',report['version'],run_id,report['image'],flush=True)
    def save():(OUT/'messages.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
    save()
    fields=[]
    for name,keys in requests().items():
        fields.append('@"'+name+'":@['+','.join('@'+json.dumps(k) for k in keys)+']')
    header='static NSDictionary *reviewedMessages(void) { return @{'+',\n'.join(fields)+'}; }\n'
    (WORK/'ReviewedMessages.h').write_text(header)
    for sdk,triple,flags,name in [
        ('macosx','arm64-apple-macos14.0',['-framework','AppKit'],'mac'),
        ('iphonesimulator','arm64-apple-ios18.0-simulator',['-F',target.parent.parent,
         '-framework','AppKitShim','-Wl,-rpath,@executable_path/iphonesimulator/Payload/MacProbe.app/Frameworks'],'sim')]:
        exe=WORK/('Messages-'+name)
        cli('xcrun','--sdk',sdk,'clang','-target',triple,'-I',WORK,'-fobjc-arc','host/MessageShape.m',
            '-Wl,-u,_NSApplicationMain','-framework','Foundation',*flags,'-o',exe,timeout=210)
        cli('codesign','--verify','--strict',exe)
        require(('IOSSIMULATOR' if name=='sim' else 'MACOS') in cli('xcrun','vtool','-show-build',exe),'unexpected platform')
    report['mac']=json.loads(cli(WORK/'Messages-mac',timeout=120))
    save()
    device,spec=create()
    try:
        report['device']=spec
        cli('xcrun','simctl','bootstatus',device,'-b',timeout=530)
        raw=cli('xcrun','simctl','spawn',device,WORK/'Messages-sim',timeout=300)
        report['sim']=json.loads(raw)
        report['originals']={k:digest(v) for k,v in images.items()}
        require(digest(target)==report['image'],'framework changed')
        save()
        rows=compare(report)
        print('MESSAGE_PASS '+json.dumps(summary(rows),sort_keys=True),flush=True)
    finally:
        run('xcrun','simctl','shutdown',device)
        run('xcrun','simctl','delete',device)
if __name__=='__main__':main()
