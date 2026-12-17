"""Local CMS integration test for the lab verifier. Never installs, exports or trusts an identity.
All keys and copies of apps live in a temporary directory. The synthetic profile is an
invalid-for-installation unit-test fixture with a non-device placeholder. No network.
"""
import argparse,datetime,plistlib,tempfile,subprocess,zipfile,re,sys,json,os
from pathlib import Path
from compare_signing import openssl,compare,snapshot,require
from test_signing import denied
def test(path,rcodesign,raw=False,inspect_candidate=None):
    baseline=snapshot(path,editor_export=raw)
    product=baseline[0]['info']['CFBundleExecutable']
    bid=baseline[0]['info']['CFBundleIdentifier']
    macid='FIXTURE123'
    fixture='UNIT-TEST-NOT-A-DEVICE'
    with tempfile.TemporaryDirectory(prefix='orchid-cms-') as d:
        stage=Path(d)
        def run(args,body=None):
            result=subprocess.run([str(x) for x in args],cwd=stage,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                timeout=200,input=body)
            if result.returncode:raise ValueError('failed local fixture '+Path(args[0]).name+' '+result.stderr.decode('utf8','replace')[-420:])
            return result.stdout
        def cert(name):
            run([openssl(),'req','-new','-newkey','rsa:2048','-nodes','-x509','-days','1',
                '-subj','/CN=Disposable Orchid Fixture '+name+'/O=Local Test Only/OU='+macid,
                '-keyout',name+'.key','-out',name+'.pem'])
            return run([openssl(),'x509','-in',name+'.pem','-outform','DER'])
        identity=cert('app')
        cert('fixture')
        permissions={'application-identifier':macid+'.'+bid,'com.apple.developer.team-identifier':macid,
                     'get-task-allow':False,'keychain-access-groups':[macid+'.'+bid]}
        opts={'Name':'Not issued by Apple. Local format check only.','TeamIdentifier':[macid],
            'ApplicationIdentifierPrefix':[macid],'ProvisionedDevices':[fixture],'DeveloperCertificates':[identity],
            'ExpirationDate':datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)+datetime.timedelta(hours=2),
            'Entitlements':permissions}
        (stage/'fixture.plist').write_bytes(plistlib.dumps(permissions))
        # Only unpack a validated lab package into its private temporary directory.
        with zipfile.ZipFile(path) as z:
            roots={n.split('/')[1] for n in z.namelist() if n.startswith('Payload/') and n.count('/')==2 and n.endswith('.app/Info.plist')}
            require(len(roots)==1,'unexpected payload')
            root=roots.pop()
            require(re.fullmatch(r'[A-Za-z][A-Za-z0-9]{0,39}\.app',root),'unexpected app name')
            for entry in z.infolist():
                name=entry.filename
                if not name.startswith('Payload/'+root+'/') or entry.is_dir():continue
                dst=stage/name
                require(stage in dst.resolve().parents and ':' not in name and '\\' not in name,'unsafe test path')
                dst.parent.mkdir(parents=True,exist_ok=True)
                dst.write_bytes(z.read(entry))
        app=stage/'Payload'/root
        fake=run([openssl(),'cms','-sign','-binary','-outform','DER','-signer','fixture.pem','-inkey','fixture.key',
                '-md','sha256','-nodetach'],plistlib.dumps(opts))
        (app/'embedded.mobileprovision').write_bytes(fake)
        run([rcodesign,'sign','--pem-file','app.pem','--pem-file','app.key','--timestamp-url','none','--digest','sha256',
             '--entitlements-xml-file','fixture.plist',app])
        candidate=stage/'non-installable-test.zip'
        with zipfile.ZipFile(candidate,'w',compression=zipfile.ZIP_STORED) as out:
            for p in app.rglob('*'):
                if p.is_file():out.write(p,p.relative_to(stage).as_posix())
        after=snapshot(candidate,True,fixture,raw)
        compare(baseline,after)
        if inspect_candidate is not None:
            inspect_candidate(candidate)
        require(after[0]['ent']==permissions,'entitlement round trip')
        require(all(not row['ent'] for row in after[1:]),'main entitlements applied to nested code')
        denied(lambda:snapshot(candidate,True,'NOT-IN-LIST',raw),'device not in profile')
        print('LOCAL_RESIGN_FIXTURE_PASS',product,'signed images',len(after),'test-only signer. Apple and NB signing untested.')
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rcodesign',type=Path)
    parser.add_argument('packages',nargs='+',type=Path)
    parser.add_argument('--raw',action='store_true')
    args=parser.parse_args()
    for p in args.packages:test(p,args.rcodesign.resolve(),args.raw)
