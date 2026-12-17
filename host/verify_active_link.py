"""Match the GUI-stage address results to the 372 files, the base run and the update."""
import argparse,json
from collections import Counter
from pathlib import Path
from active_link import check,observed,relative,validate_files
from verify_loader import write_csv
from verify_studio_link import inspect

def read(p):return json.loads(p.read_bytes())

def compare(active,old,links):
    items,groups,meta=observed(active)
    required=groups['GUI-Build-AppKit']
    check(links['activity']==meta and links['version']==old['version']=='27.3' and
          links['sdk']==old['sdk'] and links['launcher']==old['launcher'] and links['imports']==old['imports']
          and links['before']==old['before'] and links['run']!=old['run'],'different host or launcher')
    original=set(old['names'])
    check(len(original&required)==535 and set(links['names'])==required|original,'wrong scope')
    for target in ['iphoneos','iphonesimulator']:
        check(links['packages'][target]['build']=='27' and old['packages'][target]['build']=='26',
              'different editor pair')
        for flavor in ['system','editor']:
            trial=links['results'][target][flavor]
            first=old['results'][target][flavor]
            for key in ['bound','unresolved']:
                check(set(first[key])==set(trial[key])&original,'original link outcome changed')
    providers=links['panel']['observed']
    check(all(v==providers.get(k) for k,v in old['panel']['observed'].items()),'old provider changed')
    check(set(providers)==set(links['results']['iphonesimulator']['editor']['bound']),'wrong names on screen')
    counts=Counter()
    for item in items.values():counts.update(item['appkit'])
    check(set(counts)==required,'different GUI imports')
    records=[]
    for sym in sorted(required):
        row=dict(symbol=sym,files=counts[sym],startup=sym in original,open=sym in groups['GUI-Open-AppKit'],
                 sourceEditor=sym in groups['SourceEditor-AppKit'],ideSourceEditor=sym in groups['IDESourceEditor-AppKit'],
                 interfaceBuilder=sym in groups['InterfaceBuilder-AppKit'])
        for short,target in [('ios','iphoneos'),('sim','iphonesimulator')]:
            for mode in ('system','editor'):
                row[short+'_'+mode]=sym in links['results'][target][mode]['bound']
        row['provider']=providers.get(sym,'')
        records.append(row)
    return records

def verify(evidence,editor,dest):
    ref=evidence/'Active/Control-xcode-27/activity.json'
    folder=evidence/'Active/Bindings'
    rows=inspect(folder,editor,evidence/'Xcode',ref)
    items,_,_=observed(ref)
    libraries=validate_files(folder,ref)
    for row in libraries:
        row['path']=path=relative(row['image'])
        row['arch']=items[path]['arch']
        row['appkit']=len(items[path]['appkit'])
        row['platforms']=' '.join(str(n) for n in items[path]['platforms'])
    for sdk in ('iphoneos','iphonesimulator'):
        name=sdk+'-exports.txt'
        check((folder/name).read_bytes()==(evidence/'Bindings'/name).read_bytes(),'different shim exports')
    records=compare(ref,read(evidence/'Bindings/bindings.json'),read(folder/'bindings.json'))
    dest.mkdir(exist_ok=True,parents=True)
    write_csv(dest/'results.csv',rows)
    write_csv(dest/'libraries.csv',libraries)
    write_csv(dest/'symbols.csv',records)
    print('GUI_LINK_RESOLUTION_PASS',len(records),'names',len(libraries),'frameworks',
          sum(bool(r['provider']) for r in records),'verified simulator addresses')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['evidence','editor','dest']:parser.add_argument(name,type=Path)
    a=parser.parse_args()
    verify(a.evidence,a.editor,a.dest)
