"""Offline synthetic controls for optional Swift Build data-only manifests."""
from pathlib import Path
import hashlib,plistlib,sys,zipfile
from resource_seals import PREFIXES,SIGNATURE,verified_resources
from check_ipa import require

def main(package):
    root='Payload/Orchid.app/'
    with zipfile.ZipFile(package) as z:
        files={k[len(root):]:z.read(k) for k in z.namelist() if k.startswith(root+'SwiftBuild_') and not k.endswith('/')}
    require({s.split('/')[0]+'/' for s in files}==set(PREFIXES),'wrong input')
    def fingerprints(source):
        return {k:hashlib.sha256(v).hexdigest() for k,v in source.items()}
    original=fingerprints(files)
    require(verified_resources(original,files.__getitem__)==original,'changed bare files')
    def install(data,prefix):
        normal={}
        current={}
        for n,raw in data.items():
            if not n.startswith(prefix) or n.endswith(SIGNATURE):continue
            rel=n[len(prefix):]
            legacy=hashlib.sha1(raw).digest()
            item={'hash2':hashlib.sha256(raw).digest()}
            if rel.endswith('.strings'):
                legacy={'hash':legacy,'optional':True}
                item['optional']=True
            normal[rel]=legacy
            if rel!='Info.plist':current[rel]=item
        data[prefix+SIGNATURE]=plistlib.dumps(dict(files=normal,files2=current,rules={'.*':True},rules2={'.*':True}))
    for prefix in PREFIXES:install(files,prefix)
    def compare(data):
        got=verified_resources(fingerprints(data),data.__getitem__)
        require(got==original,'original resource inventory changed')
    compare(files)
    def deny(edit):
        trial=dict(files)
        edit(trial)
        try:compare(trial)
        except ValueError:return
        raise AssertionError('invalid seal or resource accepted')
    count=0
    for prefix in PREFIXES:
        key=prefix+SIGNATURE
        spec=next(s for s in files if s.startswith(prefix) and s.endswith('.xcspec'))
        def manifest(d,update):
            seal=plistlib.loads(d[key])
            update(seal)
            d[key]=plistlib.dumps(seal)
        def changed(d):
            d[spec]+=b' changed'
            install(d,prefix)
        def executable(d):
            path=prefix+'Info.plist'
            info=plistlib.loads(d[path])
            info['CFBundleExecutable']='Unexpected'
            d[path]=plistlib.dumps(info)
            install(d,prefix)
        for trial in [
            lambda d:d.pop(key),
            lambda d:d.update({key:b'x'*524289}),
            lambda d:d.update({prefix+'_CodeSignature/Other':b'x'}),
            lambda d:d.update({prefix+'Unexpected':b'x'}),
            lambda d:d.update({spec:d[spec]+b' changed'}),
            lambda d:manifest(d,lambda v:v['files2'].pop(spec[len(prefix):])),
            lambda d:manifest(d,lambda v:v['files2'][spec[len(prefix):]].update(hash2=b'\0'*32)),
            lambda d:manifest(d,lambda v:v['files2'][spec[len(prefix):]].update(optional=1)),
            lambda d:manifest(d,lambda v:v['files'].update({'Info.plist':b'x'})),
            lambda d:manifest(d,lambda v:v['rules2'].update({'x':{'unknown':True}})),
            lambda d:manifest(d,lambda v:v.update({'extra':True})),
            changed,executable]:
            deny(trial)
            count+=1
    print('RESOURCE_SEALS_PASS',len(PREFIXES),'bare and sealed',count,'rejections')
if __name__=='__main__':main(Path(sys.argv[1]))
