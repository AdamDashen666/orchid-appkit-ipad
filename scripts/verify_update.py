"""Recheck the optional build 27 against the original build 26 and its simulator control."""
import argparse,hashlib,json,plistlib,subprocess,sys,tempfile,zipfile
from pathlib import Path
from verify_studio_delivery import require,digest,load,overlay
from compare_rebuild import read
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE/'editor'))
from export_comparison import inspect

def check(root,deep=False):
    require(not sys.flags.optimize,'Python -O is not supported')
    ev=root/'Evidence'
    old=ev/'Editor'
    update=ev/'Update'
    app=root/'Update/Orchid-0.15.3-resign.ipa'
    name='Orchid-resign.ipa'
    baseline=root/'IPA'/name
    a,b=read(baseline),read(app)
    require((a['build'],b['build'])==('26','27') and a['sha']!=b['sha'] and a['specs']==b['specs'],'wrong builds')
    with zipfile.ZipFile(app) as z:
        meta=plistlib.loads(z.read('Payload/Orchid.app/Info.plist'))
        require(meta['CFBundleShortVersionString']=='0.15.3' and
                meta['CFBundleIdentifier']=='org.localtest.orchideditor','unexpected release')
    for key,data in a['parts'].items():
        current=b['parts'][key]
        require(data['loads']==current['loads'],'changed dependencies for '+key)
        print('UPDATE_CODE',key,'same instructions',data['text']==current['text'],'same file',
              data['image']==current['image'],current['text'])
        require((data['text']==current['text'])==(key!='AppKitShim'),'review change to instructions for '+key)
    def run(script,*args):
        subprocess.run([sys.executable,'-B','-X','utf8',HERE/script,*args],cwd=HERE,check=True)
    run('scripts/compare_entries.py',root)
    with tempfile.TemporaryDirectory(prefix='orchid-update-') as temp:
        work=Path(temp)
        editor=overlay(update,root/'Update',work,'Editor','Orchid',app.name)
        for part in ('engine-source.txt','service-source.txt','service-studio.json','source-compiler.json'):
            require((old/part).read_bytes()==(editor/part).read_bytes(),'different inputs '+part)
        run('scripts/compare_signing.py',editor/name)
        run('scripts/compare_rebuild.py','--record',editor/name,update/'Rebuild')
        run('scripts/parser_locations.py',editor/name,update/'Rebuild')
        run('editor/verify.py',editor)
        run('editor/retest.py',editor)
        run('scripts/test_components.py',editor)
        run('editor/studio_records.py',editor,'--pair','--negative')
        run('native/engine_inspect.py',editor/name,'--report',work/'cc.json')
        require(load(work/'cc.json')==load(editor/'packaged-compiler.json'),'different compiler report')
        oldmeta,reference,_=inspect(old)
        require(load(editor/'selected.json')==oldmeta,'different first device')
        folders=sorted(update.glob('Retest-*'))
        require([f.name for f in folders]==['Retest-'+v for v in ['18.5','26.2','26.5','27.2']],
                'four distinct M4 simulator repeats required')
        for folder in [editor,*folders]:
            meta,files,_=inspect(folder)
            if folder!=editor:
                require('13-inch' in meta['device'] and folder.name=='Retest-'+meta['runtime'],'wrong repeat profile')
                run('editor/retest.py',folder,editor)
            require(files==reference,'different 11-file set')
            require('ORCHID_PULSE_CONSOLE_PASS' in (folder/'ui.log').read_text(encoding='utf8'),'no Pulse regression')
            print('UPDATED_EXPORTS_PASS',meta['device'],meta['runtime'],len(files))
        run('editor/export_comparison.py',editor,work/'exports.csv',*folders,'--release')
        require(digest(work/'exports.csv')==digest(update/'exports.csv'),'different update export log')
        msg=update/'Messages-xcode-27'
        run('host/verify_messages.py',msg,'--editor',editor,'--original',ev/'Xcode','--csv',work/'msg.csv')
        require(digest(work/'msg.csv')==digest(msg/'messages.csv'),'different method records')
        run('scripts/verify_packaged_methods.py',root,work/'methods.json')
        run('host/verify_active_link.py',ev,editor,work/'active')
        run('host/test_active_link.py',ev)
        windows=(update/'windows.log').read_text(encoding='utf8')
        require(all(tag in windows for tag in ('WINDOWS_REPACK_PASS all 376','ARM64_MATH_PASS 90',
             'STUDIO_NEGATIVES_PASS 164','SIGNING_CONTROLS_PASS','PROFILE_TEST_PASS','Total: 42 km')),
             'missing local update checks')
        for report in ('results.csv','libraries.csv','symbols.csv'):
            require(digest(work/'active'/report)==digest(ev/'Active/Bindings'/report),'different GUI results '+report)
        require(digest(work/'methods.json')==digest(update/'method-types.json'),'different packaged method records')
        run('editor/handoff/verify_handoff.py',update/'Import-xcode-27',editor,*(['--emulate'] if deep else []))
        require('LOCAL_RESIGN_FIXTURE_PASS Orchid signed images 4' in
                (update/'resign.log').read_text(encoding='utf8'),'no four-image signing exercise')
        if deep:
            run('scripts/windows_replay.py',editor,work/'replay','--editor')
            run('scripts/test_profile.py',editor)
            run('scripts/test_signing.py',editor/name)
            run('native/arm64_math.py',editor)
            subprocess.run(['node',HERE/'editor/compiler/replay.mjs',editor,digest(editor/'TrailStats-01.wasm')],check=True)
        print('UPDATE_REVIEW_PASS',b['build'],len(folders)+1,'simulator profiles. Hardware and NB signing not tested.')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path,nargs='?',default=HERE.parent)
    p.add_argument('--deep',action='store_true')
    a=p.parse_args()
    check(a.root.resolve(),a.deep)
