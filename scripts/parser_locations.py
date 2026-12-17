"""Check path and machine-code observations for the fixed Xcode 16.4 rebuild."""
from pathlib import Path
import re,zipfile,hashlib,sys,json,struct
from windows_replay import text_section,load
from check_ipa import require
from retag import commands

BASE=b'/Users/runner/work/orchid-appkit-ipad/orchid-appkit-ipad/'
END=b'work/swift-syntax/Sources/'
def sha(data):return hashlib.sha256(data).hexdigest()
def profile(b):
    code=text_section(b)
    names=sorted(set(re.findall(rb'(/Users/runner/work/[^ \0]{1,260}?\.swift)\x00',b)))
    require(len(names)==48 and all(END in n for n in names),'SwiftSyntax input list changed')
    kinds=[struct.unpack_from('<I',b,off+8)[0] for cmd,off,size in commands(b) if cmd==0x32]
    require(len(kinds)==1 and kinds[0] in (1,2),'expected a Mac or device executable')
    return dict(codeBytes=len(code),text=sha(code),image=sha(b),platform=kinds[0],
             imports=sha(b''.join(load(b))),paths=[n.decode('utf8') for n in names])

def check(ipa,folder,previous=None):
    with zipfile.ZipFile(ipa) as z:original=profile(z.read('Payload/Orchid.app/Orchid'))
    require(original['platform']==2,'wrong reference')
    series={'editor':original}
    for k in ('canonical','nested','virtual'):
        file=folder/('Orchid-'+k)
        if k=='virtual' and not file.exists():continue
        series[k]=profile(file.read_bytes())
        row=series[k]
        print('PARSER_LOCATION',k,row['codeBytes'],row['text'],len(row['paths']),flush=True)
    require(all(r['platform']==1 and r['imports']==series['canonical']['imports']
                for k,r in series.items() if k!='editor'),'different platform or dependencies')
    base=(BASE+END).decode()
    require(all(n.startswith(base) for n in original['paths']) and series['canonical']['paths']==original['paths'],
            'wrong reference paths')
    nested=[(BASE+b'work/rebuilt/'+END).decode()+n[len(base):] for n in original['paths']]
    require(series['nested']['paths']==nested,'nested path control differs')
    if previous:
        data=json.loads((previous/'rebuild.json').read_bytes())
        require(data['original']['parts']['Orchid']['text']==original['text'] and
                data['rebuilt']['parts']['Orchid']['text']==series['nested']['text'],'first discrepancy not reproduced')
        require(set(data['original']['parts'])=={'Orchid','OrcCC','AppKitShim','OrchidPlan'} and
                data['original']['specs']==data['rebuilt']['specs'],'initial experiment missing')
        for name,r in data['original']['parts'].items():
            after=data['rebuilt']['parts'][name]
            require(after['loads']==r['loads'] and (after['text']==r['text'])==(name!='Orchid'),
                    'unexpected initial comparison')
    require(original['text']==series['canonical']['text']!=series['nested']['text'],'path control did not isolate effect')
    if 'virtual' in series:
        require(series['virtual']['paths']==original['paths'] and series['virtual']['text']==original['text'],
                'virtual name control did not preserve instructions')
    print('PARSER_LOCATION_PASS',len(series),'versions')
    return series
if __name__=='__main__':check(*map(Path,sys.argv[1:]))
