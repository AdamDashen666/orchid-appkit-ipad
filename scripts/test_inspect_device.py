"""Self-test the offline review command. Uses only synthetic labels and supplied reference archives."""
import argparse,contextlib,io,json,plistlib,sys,tempfile,zipfile
from collections import Counter
from pathlib import Path
import inspect_device as app

PRIVATE='private-field-do-not-echo-9b4c'
def require(ok,why):
    if not ok:raise ValueError(why)

def run(root,rcodesign=None):
    counts=Counter()
    def expect(path,want,base=root):
        stream=io.StringIO()
        with contextlib.redirect_stdout(stream),contextlib.redirect_stderr(stream):
            kind,note=app.inspect(path,base)
        require(kind==want,'expected '+want+' got '+kind+' '+note)
        require(not stream.getvalue() and PRIVATE not in note and 'FIXTURE123' not in note and
                'org.localtest' not in note and 'TEST-NOT-A-DEVICE' not in note,'reported personal data')
        counts[kind]+=1
    for key,item in app.ORIGINALS.items():
        require(app.metadata(root/item)==key,'build dictionary mismatch')
        expect(root/item,'original')
    ev=root/'Evidence'
    with tempfile.TemporaryDirectory(prefix='orchid-diagnostic-') as tmp:
        folder=Path(tmp)
        data=folder/(PRIVATE+'.json')
        def obj(item,want='review'):
            data.write_bytes(json.dumps(item,ensure_ascii=False).encode('utf8'))
            expect(data,want)
        def read(p):return json.loads(p.read_bytes())
        obj(None)
        obj({PRIVATE:PRIVATE})
        data.write_bytes(b'['*2000)
        expect(data,'review')
        data.write_bytes(b'{"nested": null,"nested":true}')
        expect(data,'review')
        data.write_bytes(b' '*65537)
        expect(data,'review')
        diagnostic=read(ev/'Diagnostic/Check-xcode-27/loaded.json')
        obj(diagnostic)
        diagnostic.update(platform=2,simulator=False)
        obj(diagnostic,'check')
        for field,value in [('taps',1),('taps',True),('platform','2'),('system',PRIVATE),('nested',{})]:
            obj(dict(diagnostic,**{field:value}))
        service=read(ev/'SWBuild-app-macos-26/Orchid-build.json')
        obj(service)
        service.update(environment='device',platform=2,recorded=[' '.join('device' if t=='sim' else t
            for t in row.split(' ')) for row in service['recorded']])
        obj(service,'service')
        obj(dict(service,passed=False))
        obj(dict(service,recorded=service['recorded'][1:]))
        obj(dict(service,recorded=[PRIVATE]))
        obj(read(ev/'Editor/components.json'))
        for build in ['26','27']:
            expected,_=app.device_reference(root/app.ORIGINALS['Orchid',build])
            obj(expected,'components')
            obj(dict(expected,target='simulator'))
            obj(dict(expected,build=build+'0'))
            obj(dict(expected,specs={'count':132,'digest':'0'*64}))
            obj(dict(expected,components={}))
            expected['components']['OrchidPlan']['text']='3'*64
            obj(expected)
        crash=folder/(PRIVATE+'.ips')
        crash.write_text(json.dumps({'procName':'Orchid','termination':{'namespace':'CODESIGNING'},'pid':PRIVATE}),
                         encoding='utf8')
        expect(crash,'triage')
        expect(folder/'missing.ipa','review')
        unknown=folder/(PRIVATE+'.txt')
        unknown.write_text(PRIVATE,encoding='utf8')
        expect(unknown,'review')
        altered=folder/'copy.ipa'
        altered.write_text(PRIVATE,encoding='utf8')
        expect(altered,'review')
        check=root/app.ORIGINALS['OrchidCheck','1']
        with zipfile.ZipFile(check) as z:
            info='Payload/OrchidCheck.app/Info.plist'
            meta=plistlib.loads(z.read(info))
            for changes in [{'CFBundleVersion':'5'}, {'CFBundleSupportedPlatforms':['iPhoneSimulator']},
                            {'CFBundleExecutable':PRIVATE},{}]:
                with zipfile.ZipFile(altered,'w') as out:
                    for key in z.namelist():
                        if 'OrchidTwo.framework/' not in key:
                            out.writestr(key,plistlib.dumps(dict(meta,**changes)) if key==info else z.read(key))
                expect(altered,'review')
            for name in ['../file','Payload/./file','bad\\entry',info.swapcase()]:
                with zipfile.ZipFile(altered,'w') as out:
                    out.writestr(info,z.read(info))
                    out.writestr(name,PRIVATE)
                expect(altered,'review')
        rel=app.ORIGINALS['OrchidCheck','1']
        (folder/'IPA').mkdir()
        (folder/rel).write_bytes(check.read_bytes())
        for rows in ['0'*64+'  '+rel+'\n', (app.digest(check)+'  '+rel+'\n')*2]:
            (folder/'SHA256SUMS.txt').write_text(rows,encoding='utf8')
            expect(check,'review',folder)
        def cli(code,*files):
            saved=sys.argv
            stream=io.StringIO()
            try:
                sys.argv=['inspect_device.py',*map(str,files)]
                with contextlib.redirect_stdout(stream),contextlib.redirect_stderr(stream):
                    result=app.main()
            finally:sys.argv=saved
            require(result==code and PRIVATE not in stream.getvalue(),'command output or status')
        obj(diagnostic,'check')
        cli(0,data)
        cli(1,crash,data)
        cli(2,unknown,data,crash)
        if rcodesign is not None:
            from test_resign import test
            def inspect_candidate(candidate):
                ipa=candidate.with_suffix('.ipa')
                candidate.rename(ipa)
                try:expect(ipa,'signed')
                finally:ipa.rename(candidate)
            for item in [rel,app.ORIGINALS['Orchid','27'],app.ORIGINALS['OrchidInk','1']]:
                test(root/item,rcodesign,inspect_candidate=inspect_candidate)
    print('LOCAL_INSPECTION_PASS',sum(counts.values()),dict(counts),'CLI 3. Synthetic inputs only.')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--rcodesign',type=Path)
    args=parser.parse_args()
    run(args.root.resolve(),args.rcodesign.resolve() if args.rcodesign else None)
