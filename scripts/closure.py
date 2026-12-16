"""Reconstruct candidate dependency closures, keeping weak links, SDK probes and Mac samples separate."""
import collections,csv,json,hashlib,sys
from pathlib import Path
from compare_bridges import load_symbols

weak={'LC_LOAD_WEAK_DYLIB','LC_LAZY_LOAD_DYLIB'}
def kind(path):
    if path.startswith('@'):return 'relative'
    if '/PrivateFrameworks/' in path:return 'private'
    if '/Frameworks/' in path:return 'framework'
    return 'other'
def walk(items,seed):
    queue=collections.deque([seed])
    steps={seed:[seed]}
    while queue:
        src=queue.popleft()
        for dst in items[src]['requiredCandidate']:
            if dst in steps:continue
            steps[dst]=steps[src]+[dst]
            queue.append(dst)
    return steps
def table(path,data):
    with path.open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)
def analyse(root,bridge,dest):
    symbols=load_symbols(bridge/'iphoneos-exports.txt')
    dest.mkdir(exist_ok=True,parents=True)
    summaries=[];evidence=[];needs=[];branches=[];sets=[]
    for file in sorted(root.glob('*/49513384835/Xcode_*.json')):
        d=json.loads(file.read_bytes())
        version=d['bundle']['CFBundleShortVersionString']
        assert d['count']==len(d['allImages']) and not d['errors']
        assert d['principalOwners']==[d['graphs']['IDEKit']['seed']]
        items=d['allImages']
        seen={k for instance in (d.get('host') or {}).get('instances',[]) for k in instance['comparison']['matched']}
        for role in ['main','IDEKit','DVTKit','IDEFoundation','SourceEditor','DVTFoundation','IDESourceEditor']:
            g=d['graphs'][role]
            graph=walk(items,g['seed'])
            assert sorted(graph)==g['members']
            hard=collections.defaultdict(set)
            optional=collections.defaultdict(set)
            appkit=collections.defaultdict(set)
            for key in graph:
                im=items[key]
                for s in im['appkit']:appkit[s].add(key)
                for cmd,path in im['loads']:
                    if cmd in weak:optional[path].add(key)
                    elif path in im['outsideSDK']:hard[path].add(key)
                if role=='IDEKit':
                    branches.append(dict(version=version,depth=len(graph[key])-1,image=key,hostSample=key in seen,
                        candidatePath=' > '.join(graph[key]),swiftImports=im['swiftImports'],
                        missingAppKit=len(set(im['appkit'])-symbols),outsideSDK=len(im['outsideSDK'])))
            assert set(hard)==set(g['outsideSDK']) and len(appkit)==g['numAppKit']
            missing=set(appkit)-symbols
            groups=collections.Counter(kind(x) for x in hard)
            row=dict(version=version,role=role,images=len(graph),sampleMatch=len(set(graph)&seen),directHardPaths=len(items[g['seed']]['outsideSDK']),
                outsideSDK=len(hard),private=groups['private'],framework=groups['framework'],relative=groups['relative'],other=groups['other'],
                weakAll=len(optional),weakOnly=len(set(optional)-set(hard)),both=len(set(optional)&set(hard)),
                imports=len(appkit),missing=len(missing),classes=sum(s.startswith('_OBJC_CLASS_') for s in missing),
                metaclasses=sum(s.startswith('_OBJC_METACLASS_') for s in missing),swift=sum(s.startswith('_$s') for s in missing))
            summaries.append(row)
            if role!='IDEKit':continue
            sets.append(set(hard))
            for path in sorted(set(hard)|set(optional)):
                origin=hard.get(path,set())
                soft=optional.get(path,set())
                route=min([graph[x]+[path] for x in (origin or soft)],key=lambda a:(len(a),a))
                evidence.append(dict(version=version,path=path,category=kind(path),outsideRequired=bool(origin),
                    requiredConsumers=len(origin),weakConsumers=len(soft),requiredObserved=len(origin&seen),
                    consumers=' | '.join(sorted(origin)),optional=' | '.join(sorted(soft)),sampleRoute=' > '.join(route)))
            for symbol in sorted(missing):
                uses=appkit[symbol]
                needs.append(dict(version=version,symbol=symbol,consumers=len(uses),inIDEKit=g['seed'] in uses,
                    inMacSample=len(uses&seen),images=' | '.join(sorted(uses))))
    assert len(sets)==5 and len(summaries)==35
    table(dest/'closures.csv',summaries)
    table(dest/'idekit-system-and-weak.csv',evidence)
    table(dest/'idekit-imports.csv',needs)
    table(dest/'idekit-images.csv',branches)
    common=set.intersection(*sets)
    common_abs=sorted(p for p in common if not p.startswith('@'))
    info=['# IDEKit 加载依赖','',
        '本表从各版 NSPrincipalClass 的导出者 IDEKit 出发，依照非弱链接的候选库逐层展开。当前兼容框架的符号表 SHA-256 为 '+hashlib.sha256((bridge/'iphoneos-exports.txt').read_bytes()).hexdigest()+'。','',
        '| Xcode | 映像含起点 | Mac 抽样交集 | 常规框架路径 | 私有框架路径 | 相对路径 | 其他 | 直接或间接缺少的 AppKit 名称 |',
        '|---|---:|---:|---:|---:|---:|---:|---:|']
    for r in summaries:
        if r['role']=='IDEKit':
            info.append('| {version} | {images} | {sampleMatch} | {framework} | {private} | {relative} | {other} | {missing}/{imports} |'.format(**r))
            print(info[-1])
    info+=['',f'五版共同的候选图中，有 {len(common_abs)} 条一致的必需绝对路径在对应设备 SDK 中未命中规范化存根，还有 {len(common)-len(common_abs)} 条相同的相对路径未解析。相对路径可能位于扫描范围外。这个检查无法证明某库在设备上绝对不存在。','',
        '主程序会动态取得其主类。静态主入口的加载命令无法覆盖这一层。匹配候选映像时要求基名唯一，无法替代 dyld 对 rpath、导出序号、可用性和架构的实际判定。映像交集来自 Mac 上的一次加载抽样，未抽到的映像也可能在使用功能时加载。','',
        '在 idekit-system-and-weak.csv 中，outsideRequired 表示至少一个必需加载命令未匹配当前 SDK 或候选映像。如果只有弱加载或延迟加载，不能据此认定启动一定失败。一个路径可能被不同映像以不同方式引用。weakOnly 的差集仅相对未命中的必需路径集合。','',
        'idekit-images.csv 给出每个候选映像的一条最短路径。idekit-imports.csv 中的直接与间接缺项已按名称去重。closures.csv 同时记录七个起点。','',
        '## 五版共同未匹配的必需绝对路径','']+['- '+p for p in common_abs]
    (dest/'dependency-paths.md').write_text('\n'.join(info)+'\n',encoding='utf-8')
    print('CLOSURES_VERIFIED',len(summaries),'graphs',len(common_abs),'common absolute paths',len(branches),'candidate visits')
if __name__=='__main__':analyse(*map(Path,sys.argv[1:4]))
