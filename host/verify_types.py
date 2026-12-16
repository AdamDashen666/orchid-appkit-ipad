"""Compare SDK type checks and direct symbol links with matched versions.
Source acceptance, symbol availability and runtime permission differ.
"""
from pathlib import Path
import sys,json,csv
VERSIONS=['16.4','26.3','26.6','27.1','27.2']
def require(test,why):
    if not test:raise ValueError(why)
def load(root,pattern):
    data={}
    for f in sorted(root.rglob(pattern+'-*.json')):
        d=json.loads(f.read_bytes())
        ver=d['version'] if pattern=='types' else d['summary']['version']
        require(ver not in data and f.name==pattern+'-'+ver+'.json','duplicate version or misnamed file')
        data[ver]=d
    require(sorted(data)==VERSIONS,'wrong version set '+str(sorted(data)))
    return data
def check(version,d,loader):
    rows=[]
    api={'swift-control':'control','swift-window':'applicationClass','swift-service':'service',
         'swift-process':'task','swift-connection':'connection','swift-view':None,'swift-text':'text',
         'swift-swiftui':None,'objc-control':'control','objc-task':'task','objc-connection':'connection',
         'objc-window':'applicationClass','objc-spawn':'spawn'}
    require(version==d['version']==loader['summary']['version'],'versions disagree')
    require(d['iphoneos']['sdk']==loader['summary']['sdk'],'SDK mismatch')
    link=loader['link']
    require(link['control']['linked'] and not link['negative']['linked'],'link controls failed')
    for os in ['iphoneos','macosx']:
        record=d[os]
        require(set(record)==set(api)|{'sdk'},'unexpected cases')
        for label in api:
            case=record[label]
            require(type(case['accepted'])==bool and bool(case['diagnostics'])!=case['accepted'],'ambiguous result')
            require(all('error:' in e for e in case['diagnostics']),'bad compiler diagnostics')
        require(all(record[key]['accepted'] for key in ['swift-control','objc-control','swift-swiftui']),'bad Foundation or SwiftUI control')
        require(record['swift-window']['accepted']==record['objc-window']['accepted']==(os=='macosx'),'unexpected AppKit control')
        require(record['swift-view']['accepted']==record['swift-text']['accepted']==(os=='iphoneos'),'unexpected UIKit control')
    for key,label in api.items():
        i=d['iphoneos'][key]
        rows.append({'xcode':version,'sdk':d['iphoneos']['sdk'],'case':key,'macOS_source':d['macosx'][key]['accepted'],
            'iOS_source':i['accepted'],'related_iOS_symbol':link[label]['symbol'] if label else '',
            'related_iOS_link':link[label]['linked'] if label else '',
            'iOS_first_error':next(iter(i['diagnostics']),''),'device_execution':'not tested'})
    return rows
def evaluate(types,graphs):
    data=load(types,'types')
    evidence=load(graphs,'loader')
    rows=[]
    for v in VERSIONS:
        entries=check(v,data[v],evidence[v])
        print('SDK_TYPES_AND_LINK',v,'rejected iOS source',','.join(x['case'] for x in entries if not x['iOS_source']),
              'linked despite related rejection',','.join(x['case'] for x in entries if not x['iOS_source'] and x['related_iOS_link']))
        rows.extend(entries)
    return rows
def export(rows,file):
    with open(file,'w',encoding='utf-8-sig',newline='') as out:
        writer=csv.DictWriter(out,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
if __name__=='__main__':
    rows=evaluate(Path(sys.argv[1]),Path(sys.argv[2]))
    if len(sys.argv)==4:export(rows,sys.argv[3])
