"""Condense independent macOS observations, SDK link tests and AppKit import comparisons."""
import csv, json,sys,collections,re,hashlib
from pathlib import Path
def summarize(files,output):
    entries=[]
    for path in files:
        item=json.loads(path.read_bytes())
        version=item['bundle']['CFBundleShortVersionString']
        entries.append((tuple(int(v) for v in version.split('.')),item,path))
    entries.sort(key=lambda t:t[0])
    if not entries:raise ValueError('No Xcode_*.json inputs')
    allrows,top,details=[],[],[]
    common=None
    for _,d,path in entries:
        items=d['allImages']
        source=d['bundle']['CFBundleShortVersionString']
        if d['errors'] or d['count']!=len(items):raise ValueError('incomplete scan of '+source)
        if d["principalOwners"]!=[d["graphs"]["IDEKit"]["seed"]]: raise ValueError('Check principal class again')
        instances=(d.get("host") or {}).get('instances',[])
        comparison=instances[0]["comparison"] if instances else None
        observed=set(comparison['missing']) if comparison else set()
        observed_symbols=comparison["numSymbols"] if comparison else 0
        keys=d['entitlementKeys']
        counts=collections.Counter(i['arch'] for i in items.values())
        sdk={s["framework"]:s["linked"] for s in d["test"]}
        sdk_links=[k for k in sdk if not sdk[k]]
        def direct(k):
            im=items[d['graphs'][k]['seed']]
            return str(len(im['missing']))+'/'+str(len(im['appkit']))
        row=dict(version=source,sdk=d['sdk'],images=len(items),arm64=counts['arm64'],arm64e=counts['arm64e'],
            hostInstances=len(instances),openFileObserved=any(i["sampleFileOpen"] for i in instances),
            missingSDKLink=" | ".join(sdk_links),principal=d['bundle']['NSPrincipalClass'],mainNib=d['bundle']['NSMainNibFile'],
            mainMissingAppKit=direct("main"),mainServiceManagement=" | ".join(items["main"]["serviceManagement"]),
            IDEKit=direct("IDEKit"),DVTKit=direct("DVTKit"),SourceEditor=direct("SourceEditor"),
            observedMissing=len(observed),observedImports=observed_symbols,
            observedMissingClasses=comparison["missingClasses"] if comparison else 0,
            observedMissingSwift=comparison["missingSwift"] if comparison else 0,entitlements=len(keys),
            privatePrefix=sum(k.startswith('com.apple.private.') for k in keys),metadataSHA256=hashlib.sha256(path.read_bytes()).hexdigest())
        allrows.append(row)
        for key,image in items.items():
            details.append(dict(version=source,image=key,arch=image['arch'],swiftImports=image['swiftImports'],
                appkitImports=len(image['appkit']),appkitUnresolved=len(image['missing']),weak=len(image['optional']),
                hardOutsideSDK=len(image['outsideSDK']),serviceManagement=len(image['serviceManagement'])))
        ide=items[d["graphs"]["IDEKit"]["seed"]]
        missing=set(ide["missing"])
        common=missing if common is None else common & missing
        top.append("| {version} | {images} | {arm64e} | {IDEKit} | {SourceEditor} | {DVTKit} | {observedMissing}/{observedImports} | {entitlements} |".format(**row))
    output.mkdir(exist_ok=True,parents=True)
    def table(name,rows):
        with (output/name).open("w",encoding="utf-8-sig",newline="") as stream:
            w=csv.DictWriter(stream,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    table('versions.csv',allrows);table('images.csv',details)
    (output/'idekit-common-missing.txt').write_text('\n'.join(sorted(common))+'\n',encoding='utf-8')
    (output/'xcode-matrix.md').write_text("""# Xcode 桌面版兼容性实测

| Xcode | 扫描映像 | arm64e | IDEKit | SourceEditor | DVTKit | 启动样本 | 权限键 |
|---|---:|---:|---:|---:|---:|---:|---:|
"""+'\n'.join(top)+f"""

版本数据来自同一轮 ARM64 云端测试。映像包含 Xcode 入口、顶层框架和插件。arm64e 表示扫描时选用的切片。各框架栏分别显示文档版 AppKitShim 未导出的 AppKit 符号数和该框架从 AppKit 导入的不同符号总数。其中 {len(common)} 个 IDEKit 导入在所测各版本都缺失。逐一列在 idekit-common-missing.txt。静态符号能对上也无法保证类型、方法签名或行为一致，符号数不能换算为移植完成百分比。

「启动样本」仅统计宿主原版 Xcode 收到打开示例的请求后，在指定时刻观察到的框架与扫描清单的交集。跨框架按符号去重。观察时机影响数字，结果不代表固定的最小启动集合。openFileObserved 值为 False 时没有直接看到工程文件处于打开状态。各版本都在 macOS 上启动，未在 iPadOS 启动。

权限栏是 Xcode 主可执行文件签名中的键数，并非已证实每一项都是启动必需。versions.csv 另列以 com.apple.private. 为前缀的数量。不会把这些权限复制到普通应用。images.csv 列出各映像的架构、Swift 导入和 AppKit 缺口。hardOutsideSDK 表示既未匹配到候选内置映像，也未在相应 iPhoneOS SDK 规范路径下找到存根。该项不能断言物理设备有无此系统库。源 JSON 的摘要列在版本表中。
""",encoding='utf-8')
    print(len(allrows),"versions",len(details),"scanned images",len(common),"shared missing IDEKit imports")
    print('\n'.join(top))
if __name__=='__main__':summarize([Path(s) for s in sys.argv[2:]],Path(sys.argv[1]))
