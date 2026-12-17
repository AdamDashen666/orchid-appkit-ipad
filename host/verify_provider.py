"""Cross-check the original provider with the previously observed simulator samples."""
import argparse,ast,csv,json,re
from pathlib import Path
from verify_loader import write_csv

TARGETS={'macos-15':['16.4','26.3'],'macos-26':['26.6'],'xcode-27':['27.1','27.2','27.3']}
NAME='DVTSystemPrerequisitesUI'
SYMBOL='_DVTRunModalFirstLaunchRepair'
def check(value,reason):
    if not value:raise ValueError(reason)
def inspect(folder,original=None):
    source=json.loads((folder/'provider.json').read_bytes())
    versions=TARGETS[source['profile']]
    check(set(versions)==set(source['records']),'incorrect versions')
    pids=set()
    def verify(item,name):
        check(type(item['status']) is int and item['status']==0,'uncompleted request')
        reply=item['check']
        for field in ['preflight','opened','resolved','same','negative']:
            check(type(reply[field]) is bool,'invalid result')
        check(reply['name']==name and reply['negative'] is False,'incorrect image or control')
        check(isinstance(reply['dependency'],str) and not any(c in reply['dependency'] for c in '/\\\r\n'),
              'unexpected dependency field')
        check(type(reply['pid']) is int and reply['pid']>0 and reply['pid'] not in pids,'incorrect process')
        pids.add(reply['pid'])
        if reply['opened']:
            check(reply['cause']=='none' and not reply['dependency'] and
                  (not reply['same'] or reply['resolved']),'inconsistent positive')
        else:
            check(not reply['resolved'] and not reply['same'] and reply['cause'] in
                  ('platform','architecture','signature','dependency','symbol','absent','format','other'),'inconsistent rejection')
        return reply
    sample=verify(source['control'],'ProviderControl.dylib')
    check(all(sample[f] for f in ['preflight','opened','resolved','same']),'missing positive control')
    rows=[]
    for v in versions:
        raw=source['records'][v]
        outcome=verify(raw['mac'],NAME)
        paired=verify(raw['paired'],NAME)
        check(raw['roots']==['SharedFrameworks','Frameworks'],'unexpected client paths')
        a,b=raw['before']
        check(raw['before']==raw['after'] and a!=b and all(re.fullmatch('[a-f0-9]{64}',s) for s in (a,b)),
              'broken input identity')
        check(len(raw['slices'])==2 and 'arm64' in raw['slices'][0] and
              any(k in raw['slices'][1] for k in ('arm64','arm64e')),'unexpected architectures')
        check(type(raw['checkStatus']) is int and 0<=raw['checkStatus']<=255 and
              type(raw['strongCount']) is int and raw['strongCount']>=20,
              'invalid launcher observation')
        check(type(raw['exportsAddress']) is bool and isinstance(raw['required'],list),'invalid import list')
        if v=='27.3':
            check(raw['required']==[SYMBOL] and raw['strongCount']==42 and raw['exportsAddress'],'unexpected direct provider')
        row=dict(version=v,macOS=source['host'],launcher=' '.join(raw['slices'][0]),provider=' '.join(raw['slices'][1]),
                 direct=SYMBOL in raw['required'],exported=raw['exportsAddress'],status=raw['checkStatus'],
                 preflight=outcome['preflight'],opened=outcome['opened'],address=outcome['resolved'],same=outcome['same'],
                 cause=outcome['cause'],dependency=outcome['dependency'],pairedPreflight=paired['preflight'],
                 pairedOpened=paired['opened'],pairedAddress=paired['resolved'],pairedSame=paired['same'],
                 pairedCause=paired['cause'],pairedDependency=paired['dependency'],sha256=b)
        if paired['opened']:
            check(paired['same']==paired['resolved']==raw['exportsAddress'],'different provider export')
        if original:
            log=(folder/'provider.log').read_text(encoding='utf8').splitlines()
            lines=[s for s in log if s.startswith('MAC_PROVIDER '+v+' ')]
            head=f"MAC_PROVIDER {v} {raw['slices']} {raw['required']} {raw['checkStatus']} "
            check(len(lines)==1 and len(lines[0])<=4096 and lines[0].startswith(head),'unexpected provider transcript')
            left,split,right=lines[0][len(head):].partition('} {')
            check(split and json.dumps(ast.literal_eval(left+'}'),sort_keys=True)==json.dumps(raw['mac'],sort_keys=True) and
                  json.dumps(ast.literal_eval('{'+right),sort_keys=True)==json.dumps(raw['paired'],sort_keys=True),
                  'provider transcript mismatch')
            tables=list((original/'Graph').glob('*/closure-'+v+'.json'))
            check(tables,'no previous version')
            for table in tables:
                known=json.loads(table.read_bytes())
                images={r['key'].split('/')[-1]:r for r in known['rows'] if r['kind']=='bundle'}
                check(images['Xcode']['hash']==a and images[NAME]['hash']==b and
                      images[NAME]['mac']['preflight']==outcome['preflight'],'unmatched Mac inputs')
            with (original/'Results/frameworks.csv').open(encoding='utf-8-sig',newline='') as f:
                matches=[r for r in csv.DictReader(f) if r['version']==v and r['image']==NAME]
            check(len(matches)==1 and matches[0]['sha256']==b and matches[0]['opened']=='False','no matching negative')
            row.update(simulator=matches[0]['system'],simulatorOpened=False,simulatorCause=matches[0]['result'])
        rows.append(row)
    print('PROVIDER_CONTROLS_PASS',source['profile'],len(rows),'addresses only')
    return rows
def combine(folder,original,bindings,dest):
    rows=[]
    for platform in TARGETS:rows.extend(inspect(folder/('Provider-'+platform),original))
    with (bindings/'bindings.json').open(encoding='utf8') as f:b=json.load(f)
    strong={v['name'] for v in b['launcher'] if not v['weak']}
    check(b['version']==rows[-1]['version']=='27.3' and [v for v in b['launcher'] if v['provider']==NAME and not v['weak']]==
          [dict(name=SYMBOL,provider=NAME,weak=False)],'inconsistent 27.3 provider')
    for sdk in ['iphoneos','iphonesimulator']:
        check(strong&set(b['results'][sdk]['editor']['unresolved'])=={SYMBOL},'incorrect mobile partition')
    if dest:write_csv(dest,rows)
    return rows
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('folder','original','bindings','dest'):p.add_argument(name,type=Path)
    combine(**vars(p.parse_args()))
