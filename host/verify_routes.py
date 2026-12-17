"""Join original dependency walks to per-image runtime tests, keeping both roots separate.
This reads the recorded JSON and CSV only. No Apple binaries are needed.
"""
import argparse,csv,hashlib,json,re
from collections import Counter,deque
from pathlib import Path
from verify_loader import write_csv

MAIN='MacOS/Xcode'
IDE='Frameworks/IDEKit.framework/Versions/A/IDEKit'
VERSIONS=['16.4','26.3','26.6','27.1','27.2','27.3']

def check(value,msg):
    if not value:raise ValueError(msg)

def shorten(key):return key.rsplit('/',1)[-1]

def reachable(graph,root,exclude=None):
    """One reproducible shortest route per image. Keys are paths, never basenames."""
    if exclude==root:return {}
    routes={root:(root,)}
    queue=deque([root])
    while queue:
        path=queue.popleft()
        for target in sorted(graph[path]):
            if target!=exclude and target not in routes:
                routes[target]=routes[path]+(target,)
                queue.append(target)
    return routes

def through_counts(graph,root):
    # An image counts as depending on itself. Rule 1 counts the images lost
    # from the root walk when a node is withheld. Rule 2 computes dominators
    # independently by intersecting the predecessor sets until convergence.
    present=set(reachable(graph,root))
    counts={k:len(present)-len(reachable(graph,root,k)) for k in present}
    pred={k:set() for k in present}
    for a in present:
        for z in graph[a]:pred[z].add(a)
    via={k:({k} if k==root else set(present)) for k in present}
    changed=True
    while changed:
        changed=False
        for k in sorted(present-{root}):
            new={k}|set.intersection(*(via[j] for j in pred[k]))
            if via[k]!=new:
                via[k]=new
                changed=True
    cross=Counter(item for members in via.values() for item in members)
    check(counts==dict(cross),'reachability and dominators disagree')
    return counts

def get_graph(info):
    paths=info['paths']
    summary=info['summary']
    check(set(paths)>={MAIN,IDE} and 0<len(paths)<400 and
          type(summary['images']) is int and len(paths)==summary['images'],'invalid roots or count')
    check(paths[MAIN]['parent'] is None and paths[IDE]['parent']=='@principal','principal identity')
    graph={}
    resolutions={}
    for key,item in paths.items():
        check(not key.startswith(('/','+','-','=','@')) and '\\' not in key and
              not set(key.split('/'))&{'','.','..'} and item['arch'] in ('arm64','arm64e'),'image path')
        internal=item['internal']
        check(not set(internal).intersection(item['optional']) and all(k in paths for k in internal.values()),
              'unresolved or optional dependency')
        for label,target in internal.items():
            if label.startswith('@'):
                resolutions.setdefault(label,set()).add(target)
        check(type(item['absentPairs']) is int and 0<=item['absentPairs']<=item['symbolOccurrences'].get('absent',0)
              and set(item['unmatched'])<=set(info['missingPaths']),'unmatched reference count')
        graph[key]=set(internal.values())
    # Old collectors retained just the last target per @rpath label in the
    # flat index. Each importing image kept its own complete edge table.
    flat=info['relativeResolutions']
    check(set(resolutions)==set(flat) and all(flat[k] in v for k,v in resolutions.items()),
          'flat label not represented in the original per-importer paths')
    check(sum(len(r['internal']) for r in paths.values())==summary['internalEdges'],'wrong edge count')
    for k in paths.keys()-{MAIN,IDE}:
        check(k in graph.get(paths[k]['parent'],set()),'recorded parent missing')
    a=reachable(graph,MAIN)
    b=reachable(graph,IDE)
    check(set(a)|set(b)==set(graph) and IDE not in a and MAIN not in b,'root walk differs')
    return graph,a,b

def route(keys):return ' > '.join(keys)

def inspect(src):
    raw=src.read_bytes()
    graph_data=json.loads(raw)
    version=graph_data['summary']['version']
    check(version in VERSIONS and src.name=='loader-'+version+'.json','unexpected version')
    closure=json.loads(src.with_name('closure-'+version+'.json').read_bytes())
    check(closure['version']==version and closure['graph']==hashlib.sha256(raw).hexdigest(),'different graph')
    bundle=[r for r in closure['rows'] if r['kind']=='bundle']
    entries={r['key']:r for r in bundle}
    graph,launcher,principal=get_graph(graph_data)
    check(len(bundle)==len(entries) and set(entries)==set(graph),'mismatched image set')
    complete=set()
    for k,node in graph_data['paths'].items():
        stats=node['symbolOccurrences']
        check(not stats.get('ambiguous') and not stats.get('unassigned'),'incomplete import audit')
        if not node['unmatched'] and not node['absentPairs'] and not stats.get('otherProvider'):
            complete.add(k)
    through=through_counts(graph,IDE)
    incoming=Counter(target for choices in graph.values() for target in choices)
    rows=[]
    for k in sorted(graph):
        rec=entries[k]
        src_item=graph_data['paths'][k]
        check(rec['hash']==rec['finalHash'] and re.fullmatch('[0-9a-f]{64}',rec['hash']) and
              rec['arch']==src_item['arch'],'binary changed')
        walk=set(reachable(graph,k))
        optional=sum(len(graph_data['paths'][path]['optional']) for path in walk)
        rows.append(dict(version=version,image=shorten(k),path=k,architecture=rec['arch'],
           direct=len(graph[k]),incoming=incoming[k],unmatchedPaths=len(src_item['unmatched']),
           absentPairs=src_item['absentPairs'],otherProvider=src_item['symbolOccurrences'].get('otherProvider',0),
           noDirectGap=k in complete,walkImages=len(walk),walkOptionalLibraries=optional,noWalkGap=walk<=complete,
           launcherRoute=route(launcher.get(k,())),
           ideRoute=route(principal.get(k,())),ideThrough=through.get(k,0),
           hash=rec['hash'],loadResult=''))
    counts=Counter(len(v)-1 for v in principal.values())
    summary=dict(version=version,images=len(graph),launcher=len(launcher),principal=len(principal),
                 shared=len(launcher.keys()&principal.keys()),directIDE=len(graph[IDE]),
                 steps=' '.join(str(counts[n]) for n in range(max(counts)+1)),
                 distinctMissingPairs=graph_data['summary']['missingPairs'])
    edges=[dict(version=version,source=k,installName='LC '+label,destination=target)
           for k,node in sorted(graph_data['paths'].items())
           for label,target in sorted(node['internal'].items())]
    return rows,summary,edges

def match_loads(rows,records):
    index={r['path']:r for r in records}
    check(len(index)==len(records)==len(rows)-1 and set(index)=={r['path'] for r in rows}-{MAIN},
          'loader coverage differs')
    for row in rows:
        if row['path']==MAIN:continue
        control=index[row['path']]
        check(row['version']==control['version']=='27.3' and control['image']==row['image'] and
              control['sha256']==row['hash'] and control['architecture']==row['architecture'] and
              control['opened']=='False' and control['result']==
              ('architecture' if row['architecture']=='arm64e' else 'platform'),'loader input mismatch')
        row['loadResult']=control['result']

def join(evidence,dest):
    all_versions={}
    for path in sorted((evidence/'Xcode/Graph').glob('*/loader-*.json')):
        rows,summary,edges=inspect(path)
        v=summary['version']
        if v in all_versions:check(all_versions[v]==(rows,summary,edges),'independent same-version records differ')
        all_versions[v]=rows,summary,edges
    check(set(all_versions)==set(VERSIONS),'not all six versions were measured')
    latest=all_versions['27.3'][0]
    with (evidence/'ClosureLoads/load.csv').open(encoding='utf-8-sig',newline='') as f:
        match_loads(latest,list(csv.DictReader(f)))
    direct=[r for r in latest if r['noDirectGap'] and r['path']!=MAIN]
    whole=[r for r in latest if r['noWalkGap'] and r['path']!=MAIN]
    check((len(direct),len(whole),sum(not x['walkOptionalLibraries'] for x in whole))==(39,26,12)
          and all(r['loadResult']=='platform' for r in direct),'observed loading controls changed')
    print('PLATFORM_REJECTION_DESPITE_MATCH',len(direct),'direct,',len(whole),'with reachable references')
    result=[]
    overview=[]
    all_edges=[]
    for v in VERSIONS:
        rows,summary,edges=all_versions[v]
        all_edges.extend(edges)
        check((summary['launcher'],summary['shared'])==((3,2) if v=='27.3' else (1,0)) and
              summary['images']==summary['principal']+1,'unexpected roots')
        if v=='27.3':
            check({x['image'] for x in rows if x['launcherRoute']}==
                  {'Xcode','DVTSystemPrerequisitesUI','DVTSystemPrerequisites'},'unexpected direct walk')
            check(summary['steps']=='1 28 32 16 1','unexpected principal distances')
        result.extend(rows)
        overview.append(summary)
    dest.mkdir(exist_ok=True,parents=True)
    write_csv(dest/'routes.csv',result)
    write_csv(dest/'roots.csv',overview)
    write_csv(dest/'edges.csv',all_edges)
    print('DEPENDENCY_ROUTES_PASS',len(result),'images,',len(all_edges),
          'edges across 6 versions, 78 loads independently matched')

def test():
    graph={'a':{'b','c'},'b':{'d'},'c':{'d'},'d':{'a','e'},'e':set(),'x':{'d'}}
    check(through_counts(graph,'a')=={'a':5,'b':1,'c':1,'d':2,'e':1},'cycle, diamond and isolation')
    check(reachable(graph,'a')['e']==('a','b','d','e'),'unstable shortest route')
    check(reachable(graph,'a','d')=={'a':('a',),'b':('a','b'),'c':('a','c')},'wrong exclusion')
    copies={'x':{'one/lib','two/lib'},'one/lib':set(),'two/lib':set()}
    check(len(reachable(copies,'x'))==3,'different paths conflated')
    record=dict(path='path',version='27.3',image='item',sha256='d'*64,architecture='arm64',
                opened='False',result='platform')
    sample=[dict(path=MAIN),dict(path='path',version='27.3',image='item',architecture='arm64',hash='d'*64)]
    match_loads(sample,[record])
    negatives=[[],[record,record]]+[[dict(record,**{name:'X'})] for name in record]
    for invalid in negatives:
        try:match_loads(sample,invalid)
        except ValueError:continue
        raise AssertionError('accepted changed loader result')
    print('ROUTE_CONTROLS_PASS',len(negatives),'bad loader records rejected; cycles, ties and duplicate basenames covered')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('evidence',type=Path)
    p.add_argument('dest',type=Path)
    args=p.parse_args()
    test()
    join(args.evidence,args.dest)
