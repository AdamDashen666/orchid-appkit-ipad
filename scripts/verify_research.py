"""Validate the lab's own fixtures and regenerate the two distinct dependency studies offline."""
from pathlib import Path
import sys,json,zipfile,hashlib,tempfile
from check_ipa import require
from compare_bridges import compare
from closure import analyse
from device_report import read
def source(root,archive):
    data=root/'Evidence/Reference'
    records=json.loads((data/'upstream-inventory.json').read_bytes())
    require(len(records)==36 and sum(x['lines'] for x in records.values())==3685,'upstream inventory')
    with zipfile.ZipFile(root/'Source'/archive) as bundle:
        entries=[n for n in bundle.namelist() if '/reference/' in n and not n.endswith('/')]
        require(len(entries)==len(records),'reference file count')
        for name in entries:
            rel=name.split('/reference/',1)[1]
            b=bundle.read(name)
            require(hashlib.sha256(b).hexdigest()==records[rel]['sha256'] and len(b.splitlines())==records[rel]['lines'],'snapshot mismatch '+rel)
    require(json.loads((data/'issues-recheck.json').read_bytes())==[[]],'issue snapshot requires review')
    print('REFERENCE_INVENTORY_PASS',archive,len(records))
def matrix(evidence,product='RichText/Text-macos-15',target='Matrix'):
    inputs=evidence/'Images'
    docs=inputs/'mac15/49523675798/out'
    versions=[]
    for p in sorted(inputs.glob('*/49513384835/Xcode_*.json')):
        d=json.loads(p.read_bytes())
        require(not d['errors'] and d['count']==len(d['allImages']),'incomplete images')
        require(d['bundle']['NSPrincipalClass']=='IDEApplication' and d['principalOwners']==['Frameworks/IDEKit.framework'],'entry owner')
        require(len(d['entitlementKeys'])==len(set(d['entitlementKeys']))>0,'unreadable host entitlements')
        versions.append((d['bundle']['CFBundleShortVersionString'],d['count'],len(d['entitlementKeys'])))
    require(versions==[('16.4',369,50),('26.3',407,56),('26.6',421,58),('27.1',441,60),('27.2',441,61)],'different desktop sweep')
    print('DESKTOP_MATRIX_PASS',sum(n for v,n,k in versions),'version, images, entitlement key counts',versions)
    with tempfile.TemporaryDirectory() as tmp:
        generated=Path(tmp)
        compare(inputs,evidence/'Swift',generated,evidence/'Navigator/Navigator-macos-15',evidence/product)
        analyse(inputs,evidence/product,generated)
        for file in generated.iterdir():
            require(file.read_text(encoding='utf-8-sig')==(evidence/target/file.name).read_text(encoding='utf-8-sig'),'matrix differs '+file.name)
    print('BRIDGE_AND_CANDIDATE_GRAPH_REPLAY_PASS',product)
def controls(evidence):
    def log(name):return (evidence/name).read_text(encoding='utf-8')
    require(read(evidence/'Reference/control.stderr')['kind']=='library','expected negative control')
    require('LAB_ENTRY WINDOW_READY' in log('Entry/entry.log'),'no window')
    require('Symbol not found: _OBJC_CLASS_$_NSDocumentController' in log('Entry/docMissing.log'),'document missing control')
    for key in ['DOCUMENT_READ_PASS','DOCUMENT_REUSE_PASS','DOCUMENT_BOUNDARY_PASS']:require(key in log('Entry/doc.log'),key)
    require('pipeline FAILED' in log('Entry/metal-macosx.log') and 'Target OS is incompatible' in log('Entry/metal-macosx.log'),'no platform control')
    require('pipeline OK' in log('Entry/metal-iphonesimulator.log'),'no simulator pipeline')
    require('MENU_CALLBACKS_PASS' in log('Menu/menu.log') and 'MENU_CALLBACKS_PASS' not in log('Menu/menuMissing.log'),'menu controls')
    require('Symbol not found:' in log('Swift/missing.log') and 'IndexPath' in log('Swift/missing.log'),'swift missing import')
    require('SWIFT_TOUCH_PASS Routes Drink Summary' in log('Swift/ui.log') and '** TEST SUCCEEDED **' in log('Swift/ui.log'),'Swift UI evidence')
    print('ENTRY_DOCUMENT_MENU_METAL_SWIFT_PASS')
def workspace(folder):
    d=json.loads((folder/'schemes.json').read_bytes())['workspace']
    require(set(d['schemes'])=={'Orchard','TrailStats'},'incorrect schemes')
    log=(folder/'collection.log').read_text(encoding='utf-8')
    require('ORCHID_WORKSPACE_READER_PASS' in log and 'XCODE_WORKSPACE_PASS' in log,'collection controls')
    for scheme in d['schemes']:
        require('** BUILD SUCCEEDED **' in (folder/('workspace-'+scheme+'.log')).read_text(encoding='utf-8'),'workspace build')
    require((folder/'workspace-output.txt').read_text().strip()=='Total: 42 km','workspace result')
    with zipfile.ZipFile(folder/'Expedition-workspace.zip') as z:
        require(z.testzip() is None,'workspace zip')
        data=z.read('Expedition/Expedition.xcworkspace/contents.xcworkspacedata')
        require(b'group:Trails' in data and b'container:Orchard/Orchard.xcodeproj' in data,'relative workspace references')
        for path in ['Trails/TrailStats','Orchard/Orchard']:
            require(b'PBXNativeTarget' in z.read('Expedition/'+path+'.xcodeproj/project.pbxproj'),'native target absent')
    print('XCODE_WORKSPACE_CONTROL_PASS',folder.name)
def check(root):
    require(__debug__,'enable Python assertions')
    for f in sorted((root/'Source').glob('*.zip')):source(root,f.name)
    evidence=root/'Evidence'
    controls(evidence)
    matrix(evidence)
    if (evidence/'Bindings').is_dir():
        matrix(evidence,'Bindings/Binding-macos-15','Matrix-Bindings')
    for p in sorted((evidence/'Workspace').glob('*/schemes.json')):workspace(p.parent)
if __name__=='__main__':check(Path(sys.argv[1]).resolve())
