"""Check the original and independently reassembled device packages without trusting ZIP timestamps."""
from pathlib import Path
import json,hashlib,sys,zipfile,plistlib,re
from windows_replay import load,text_section
from check_ipa import require

def sha(raw):return hashlib.sha256(raw).hexdigest()
def read(path):
    out=dict(sha=sha(path.read_bytes()),parts={})
    base='Payload/Orchid.app/'
    with zipfile.ZipFile(path) as app:
        info=plistlib.loads(app.read(base+'Info.plist'))
        require(info['CFBundleExecutable']=='Orchid' and info['CFBundleSupportedPlatforms']==['iPhoneOS'] and
            info['MinimumOSVersion']=='18.0','different product')
        out['build']=info['CFBundleVersion']
        for name in ('Orchid','AppKitShim','OrcCC','OrchidPlan'):
            rel=name if name=='Orchid' else 'Frameworks/'+name+'.framework/'+name
            raw=app.read(base+rel)
            out['parts'][name]=dict(text=sha(text_section(raw)),loads=sha(b''.join(load(raw))),image=sha(raw))
        parts={k[len(base):]:sha(app.read(k)) for k in app.namelist() if k.startswith(base) and k.endswith('.xcspec')}
        require(len(parts)==132,'build rules missing')
        out['specs']=sha(json.dumps(parts,sort_keys=True).encode())
    return out

def compare(original,new):
    require(original['build']==new['build'] and original['specs']==new['specs'],'other build or resources')
    require(set(original['parts'])==set(new['parts'])=={'Orchid','AppKitShim','OrcCC','OrchidPlan'},'component inventory')
    differences=[]
    for key,first in original['parts'].items():
        second=new['parts'][key]
        require(first['loads']==second['loads'],'different deployment or dependencies '+key)
        print('REBUILD_TEXT',key,first['text']==second['text'],second['text'])
        if first['text']!=second['text']:differences.append(key)
    require(not differences,'investigate changed instructions '+str(differences))
    print('REBUILD_COMPARE_PASS',original['build'],'same full IPA',original['sha']==new['sha'])

def verify_record(original,folder):
    record=json.loads((folder/'rebuild.json').read_bytes())
    first=read(original)
    require(first==record['original'],'source IPA changed')
    new=record['rebuilt']
    require(re.fullmatch('[a-f0-9]{64}',new['sha']) and
        all(re.fullmatch('[a-f0-9]{64}',v['image']) for v in new['parts'].values()),'invalid image digests')
    compare(first,new)
    lines=lambda name:(folder/name).read_text(encoding='utf8',errors='replace').splitlines()
    output=lines('compare.log')
    require(any(s.startswith('PREPARED_BUILD_TREE ') for s in lines('restore.log')),'no input restoration')
    require('IPA SHA256 '+new['sha'] in lines('verify.log') and
        any(s.startswith(new['sha']+' ') and s.endswith('out/Orchid-resign.ipa') for s in lines('rebuild.log')),
        'inconsistent new package hash')
    for name,r in new['parts'].items():
        require(output.count('REBUILD_TEXT '+name+' True '+r['text'])==1,'inconsistent rebuild log')
    require(output.count('REBUILD_COMPARE_PASS '+first['build']+' same full IPA '+str(new['sha']==first['sha']))==1,
            'rebuild conclusion mismatch')
    print('REBUILD_LOG_MATCH',len(new['parts']),'components')

if __name__=='__main__' and '--record' in sys.argv:
    verify_record(Path(sys.argv[2]),Path(sys.argv[3]))
elif __name__=='__main__':
    original,rebuilt,dest=map(Path,sys.argv[1:])
    a,b=map(read,[original,rebuilt])
    dest.write_text(json.dumps({'original':a,'rebuilt':b},indent=2,sort_keys=True)+'\n',encoding='utf8')
    compare(a,b)
