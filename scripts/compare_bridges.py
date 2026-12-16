"""Compare the same AppKit imports with independently compiled compatibility frameworks."""
from pathlib import Path
import json,sys,csv,collections
def load_symbols(p):
    names={x.strip() for x in p.read_text().splitlines() if x.startswith("_")}
    if len(names)<20:raise ValueError("incomplete exports "+str(p))
    return names
def compare(root,swift,dest):
    base=load_symbols(root/"mac15/49513384835/shim.txt")
    doc=load_symbols(root/"mac15/49523675798/out/doc-exports-doc.txt")
    upgraded=load_symbols(swift/"iphoneos-exports.txt")
    assert len({k for k in upgraded if 'IndexPathV6AppKitE' in k and not k.endswith('MV')})>=3
    assert {'_OBJC_CLASS_$_NSSearchField','_OBJC_CLASS_$_NSDocument','_OBJC_CLASS_$_NSSplitView'}<=upgraded
    details=[]
    grouped=[]
    selected=set()
    files=sorted(root.glob("*/49513384835/Xcode_*.json"))
    assert len(files)==5
    sets={}
    for p in files:
        data=json.loads(p.read_bytes())
        version=data['bundle']['CFBundleShortVersionString']
        imgs=data['allImages']
        assert len(imgs)==data['count'] and not data['errors']
        for role in ["main","IDEKit","SourceEditor","DVTKit","IDESourceEditor"]:
            name=data["graphs"][role]["seed"]
            image=imgs[name]
            imported=set(image['appkit'])
            # The original per-run static scan used that runner's own shim.
            assert set(image["missing"])==imported-load_symbols(p.parent/"shim.txt")
            if role=="IDEKit":sets[version]=imported-upgraded
            for sym in sorted((imported-base) & upgraded):
                selected.add(sym)
                details.append(dict(version=version,image=role,symbol=sym))
            grouped.append(dict(version=version,role=role,imports=len(imported),previous=len(imported-base),
                                afterDocuments=len(imported-doc),afterSwift=len(imported-upgraded),
                                newMatches=len((imported-base)&upgraded),noLongerMatched=len((imported&base)-upgraded)))
    dest.mkdir(exist_ok=True,parents=True)
    def write_csv(name,rows):
        with (dest/name).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]))
            w.writeheader();w.writerows(rows)
    write_csv('bridge-comparison.csv',grouped)
    write_csv('new-matches.csv',details)
    common=set.intersection(*sets.values())
    (dest/'idekit-still-missing.txt').write_text('\n'.join(sorted(common))+'\n',encoding='utf-8')
    text=['# AppKit 兼容实验的实际影响','',
          '表中为框架导入但各次兼容层未导出的 AppKit 符号数量。按名称匹配，不代表功能实现或 ABI 全面兼容。参考基线和 Swift 实验使用 iPhoneOS 版本的导出表，文档实验中间列来自同一源码的模拟器导出表。','',
          '| Xcode | 映像 | 导入 | 初始编辑器 | 增加文档 | 增加 Swift 和控件 |','|---|---|---:|---:|---:|---:|']
    for row in grouped:
        if row['role'] in ('IDEKit','SourceEditor','DVTKit'):
            text.append('| {version} | {role} | {imports} | {previous} | {afterDocuments} | {afterSwift} |'.format(**row))
    text+=['',f'五版 IDEKit 仍共同缺少 {len(common)} 个导入名。详见 idekit-still-missing.txt。','',
           'StudioDocument 试验打开了本地文档，验证同一文档只建一个实例。Studio Swift 试验中，缺少 Swift 的 IndexPath 扩展时出现了 dyld 符号错误，加入对应的初始化方法、item 和 section 后，搜索与切换文件的交互通过。字体和颜色采用单独的 Objective-C 类名，链接时提供兼容的符号别名。','',
           '本次新增匹配的不同名称如下。这里只统计主程序、IDEKit、DVTKit、SourceEditor 与 IDESourceEditor。','']
    text += ['- '+chr(96)+s+chr(96) for s in sorted(selected)]
    text+=['','上述结果适用于实验的单个兼容框架。Orchid 使用针对编辑器的单独构建。未在 iPadOS 加载 Apple IDEKit。']
    (dest/'bridge-comparison.md').write_text('\n'.join(text)+'\n',encoding='utf-8')
    print('Observed',len(grouped),'comparisons,',len(selected),'new symbol-name matches,',len(common),'remaining shared IDEKit imports')
    if any(x['noLongerMatched'] for x in grouped):print("Check for dropped names",grouped)
if __name__=='__main__':compare(*map(Path,sys.argv[1:4]))
