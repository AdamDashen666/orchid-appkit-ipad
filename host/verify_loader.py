"""Check complete loader report sets locally without Apple tools or Apple binaries."""
from pathlib import Path
import json,csv,sys,hashlib,collections,argparse

def require(test,message):
    if not test:raise ValueError(message)
def check(d,bridge):
    info=d['summary']
    nodes=d['paths']
    seed='Frameworks/IDEKit.framework/Versions/A/IDEKit'
    require('MacOS/Xcode' in nodes and seed in nodes,'entry image missing')
    require(nodes[seed]['parent']=='@principal' and nodes['MacOS/Xcode']['parent'] is None,'wrong roots')
    require(set(d['importAudit'])=={'Xcode','IDEKit'},'missing import audit')
    for item in d['importAudit'].values():
        require(item['upstream']>0 and item['independent']>=item['intersection']>0,'bad import control')
        require(item['commonSymbols']==item['upstreamSymbols'],'reference import missing from nm')
    require(len(nodes)==info['images'],'graph size')
    require(sum(len(v['internal']) for v in nodes.values())==info['internalEdges'],'edge count')
    require(collections.Counter(v['arch'] for v in nodes.values())==info['architectures'],'wrong architecture totals')
    require(set(info['architectures'])<={'arm64','arm64e'},'unexpected architecture')
    require(not d['unresolvedImportOwners'],'unassigned import providers')
    todo=['MacOS/Xcode',seed]
    seen=set()
    while todo:
        item=todo.pop()
        if item in seen:continue
        seen.add(item)
        for edge in nodes[item]['internal'].values():
            require(edge in nodes,'edge target missing')
            if edge not in seen:todo.append(edge)
    require(seen==set(nodes),'disconnected image')
    for name,n in nodes.items():
        if name in (seed,'MacOS/Xcode'):continue
        require(name in nodes[n['parent']]['internal'].values(),'broken predecessor')
        require(not n['symbolOccurrences'].get('ambiguous') and not n['symbolOccurrences'].get('unassigned'),'incomplete owner mapping')
    unavailable={p for node in nodes.values() for p in node['unmatched']}
    require(unavailable==set(d['missingPaths']) and len(unavailable)==info['unmatchedPaths'],'missing paths differ')
    require(set(info['unresolvedRelative'])=={p for p in unavailable if p.startswith('@')},'relative path mismatch')
    require(sum(d['missingByOwner'].values())==info['missingPairs'],'wrong missing imports')
    require(sum(d['otherByOwner'].values())==info['otherProviderPairs'],'wrong remapped imports')
    names=set(d['appkit'])
    needed=set(d['appkitRequired'])
    unknown=set(d['appkitWithoutSDKProvider'])
    remap=set(d['appkitWithOtherSDKProvider'])
    require(len(names)==info['appkitNames'] and len(needed)==info['appkitStrongNames'] and needed<=names,'wrong AppKit count')
    require(needed==unknown|remap and not unknown&remap,'AppKit provider discrepancy')
    require(len(unknown)==d['missingByOwner']['AppKit'] and len(remap)==d['otherByOwner']['AppKit'],'AppKit totals')
    link=d['link']
    require(link['control']['linked'] and not link['negative']['linked'],'link controls failed')
    require(all(record['linked'] or 'undefined symbol' in record['error'].lower() for record in link.values()),'unexplained link failure')
    return dict(version=info['version'],sdk=info['sdk'],images=len(nodes),arm64e=info['architectures'].get('arm64e',0),
                edges=info['internalEdges'],relative=len(info['unresolvedRelative']),absolute=sum(p.startswith('/') for p in unavailable),
                unmatchedPairs=info['missingPairs'],differentProvider=info['otherProviderPairs'],
                appkit=len(names),appkitStrong=len(needed),strongUnmatched=len(needed-bridge),
                strongUnmatchedOtherSDK=len(remap-bridge),strongUnmatchedAnySDK=len(unknown-bridge),
                strongMissingNonAppKit=info['missingPairs']-len(unknown))
def write_csv(file,rows):
    with file.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
def summarize(folder,bridge,dest):
    require(bridge.is_file(),'need a framework nm export list')
    provided={x.strip() for x in bridge.read_text().splitlines() if x.startswith('_')}
    require(len(provided)>60,'incomplete compatibility framework')
    rows=[];links=[];audit=[];relative=[];arms=[];remaining=[];unknown=[];common=[]
    for f in sorted(folder.rglob('loader-*.json')):
        d=json.loads(f.read_bytes())
        result=check(d,provided)
        version=result['version']
        require(f.name=='loader-'+version+'.json','wrong filename')
        rows.append(result)
        remaining.append(set(d['appkitRequired'])-provided)
        unknown.append(set(d['appkitWithoutSDKProvider'])-provided)
        common.append(set(p for p in d['missingPaths'] if p.startswith('/')))
        for name,item in d['importAudit'].items():
            audit.append(dict(version=version,image=name,**item))
        for name,item in d['link'].items():
            links.append(dict(version=version,control=name,symbol=item['symbol'],frameworks=' '.join(item['frameworks']),linked=item['linked']))
        for path,target in d['relativeResolutions'].items():
            relative.append(dict(version=version,requested=path,resolved=target))
        for image,data in d['paths'].items():
            if data['arch']=='arm64e':arms.append(dict(version=version,image=image,parent=data['parent']))
        print('LOADER_GRAPH_PASS',result)
    versions=[r['version'] for r in rows]
    require(versions==['16.4','26.3','26.6','27.1','27.2'],'expected five different observations '+str(versions))
    dest.mkdir(parents=True,exist_ok=True)
    for file,data in [('loader-summary',rows),('typed-vs-link',links),('import-cross-check',audit),('relative',relative),('arm64e',arms)]:
        write_csv(dest/(file+'.csv'),data)
    shared=set.intersection(*remaining)
    missed=set.intersection(*unknown)
    absent=set.intersection(*common)
    for label,values in [('strong-appkit-unmatched',shared),('no-sdk-provider',missed),('unmatched-system-paths',absent)]:
        (dest/(label+'.txt')).write_text('\n'.join(sorted(values))+'\n',encoding='utf-8')
    record={'versions':versions,'sharedUnmatchedStrongAppKit':len(shared),'sharedNoIndexProvider':len(missed),
            'sharedAbsentPaths':len(absent),'bridgeSHA256':hashlib.sha256(bridge.read_bytes()).hexdigest()}
    (dest/'intersection.json').write_text(json.dumps(record,indent=2)+'\n')
    print('LOADER_REPORT_PASS',record)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('data',type=Path)
    p.add_argument('exports',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    summarize(a.data,a.exports,a.output)
