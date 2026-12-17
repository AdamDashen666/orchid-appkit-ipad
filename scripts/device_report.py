"""Offline, allow-listed triage for an Orchid crash, jetsam report or installation error.
Reads a local text/IPS file. Never includes paths, raw lines or identifiers in output.
This is a hint for the next test, not device verification.
"""
from pathlib import Path
import argparse,json,re,sys
LIMIT=16*1024*1024
APPS={'MacProbe','Orchid','Orchard','Pulse','OrchidNative','OrchidCheck','OrchidBuild','OrchidForge','Xcode'}
LIBS=['OrchidOne','OrchidTwo','AppKitShim','OrcCC','OrchidPlan','StudioKit','AppKit','ServiceManagement','IDEKit','Swift','WebKit','UIKit']
HINTS={
 'extension_prefix':'检查主应用与扩展的标识符。此类拒绝发生在启动前。Orchid 原包没有应用扩展。',
 'platform':'核对 Mach-O 的目标平台。实机需使用 iPhoneOS 设备包，模拟器构件不能用于真机。',
 'library':'检查丢失的库。先对比原包和重签包的嵌套框架及加载路径。',
 'symbol':'检查应用和内嵌框架是否来自同一次构建。找到库后仍可能缺少所需符号。',
 'signing':'检查描述文件、签名身份、有效期及嵌套签名。仅凭日志不能判断证书信任。',
 'memory':'查看系统内存终止记录，保存编辑后从单个小文件开始复测。',
 'resource':'系统报告了资源限制。继续核对 CPU 时间、内存和前台响应。',
 'watchdog':'检查启动或构建期间主线程是否长时间无响应。',
 'selector':'检查调用的 AppKit 方法是否由当前兼容框架实现。',
 'crash':'记录发生时的步骤、版本及异常类型。此摘要无法确定根因。',
 'other':'信息不足。确认报告来自目标应用，并区分安装、启动、编辑与编译阶段。'
}
def parsed(text):
    try:
        decoder=json.JSONDecoder()
        data,at=decoder.raw_decode(text.lstrip())
        rest=text.lstrip()[at:].strip()
        if not isinstance(data,dict):return {},{}
        if rest:
            second=json.loads(rest)
            if type(second) is dict:return data,second
            return {},{}
        return data,data
    except (RecursionError,ValueError):return {},{}
def asdict(x):return x if type(x) is dict else {}
def enum(x,allowed):return x if type(x) is str and x in allowed else None
def triage(text):
    header,d=parsed(text)
    process=enum(d.get('procName'),APPS) or enum(header.get('app_name'),APPS)
    term=asdict(d.get('termination'))
    exc=asdict(d.get('exception'))
    space=enum(term.get('namespace'),['DYLD','CODESIGNING','SPRINGBOARD','FRONTBOARD','RUNNINGBOARD','SIGNAL','JETSAM','WATCHDOG'])
    error=enum(exc.get('type'),['EXC_BAD_ACCESS','EXC_BAD_INSTRUCTION','EXC_CRASH','EXC_BREAKPOINT','EXC_RESOURCE','EXC_GUARD','EXC_ARITHMETIC'])
    targets=[]
    for entry in d.get('processes',[]) if type(d.get('processes')) is list else []:
        item=asdict(entry)
        name=enum(item.get('name'),APPS)
        reason=enum(item.get('reason'),['per-process-limit','highwater','vm-pageshortage','memory-pressure','vnode-limit','compressor-space-shortage'])
        if name and reason and reason!='vnode-limit':targets.append(name)
    # Do not report a jetsam failure merely because a process appeared in a list.
    if 'processes' in d:
        category='memory' if len(targets)==1 else 'other'
        process=targets[0] if len(targets)==1 else None
        evidence=''
    else:
        evidence=text if not d else json.dumps([term,exc,d.get('asi'),d.get('lastExceptionBacktrace')],ensure_ascii=False)
        low=evidence.casefold()
        category='other'
        if 'identifier prefix' in low or 'mismatched bundle ids' in low:category='extension_prefix'
        elif any(s in low for s in ['platform and cpu architecture','incompatible platform','wrong architecture',
                'missing compatible arch','incompatible architecture','no matching architecture']):category='platform'
        elif space=='CODESIGNING' or any(s in low for s in ['code signature invalid','invalid code signature','provisioning profile','0xe8008015','0xe8008018','0xe8008016','code signing blocked']):category='signing'
        elif 'symbol not found' in low or 'missing symbol' in low:category='symbol'
        elif 'library not loaded' in low or 'library missing' in low:category='library'
        elif 'unrecognized selector' in low:category='selector'
        elif space=='WATCHDOG' or '0x8badf00d' in low or term.get('code')==0x8badf00d:category='watchdog'
        elif error=='EXC_RESOURCE':category='resource'
        elif error or space:category='crash'
    libraries=[]
    if category in ['symbol','library','platform','signing']:
        libraries=[name for name in LIBS if re.search(r'(?<![A-Za-z0-9_])'+name+r'(?:\.framework|(?=[^a-zA-Z0-9_]|$))',evidence)]
    return dict(process=process or 'unknown',kind=category,exception=error,namespace=space,mentionedFrameworks=libraries,
                nextCheck=HINTS[category],physicalSuccessInferred=False)
def read(path):
    with path.open('rb') as f:raw=f.read(LIMIT+1)
    if len(raw)>LIMIT:raise ValueError()
    return triage(raw.decode('utf-8-sig','strict'))
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file',type=Path)
    args=parser.parse_args()
    try:result=read(args.file)
    except (ValueError,OSError,RecursionError,OverflowError):
        print('无法读取。请使用 16 MiB 内的 UTF-8 日志或单份 .ips 报告。',file=sys.stderr)
        return 2
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0
if __name__=='__main__':raise SystemExit(main())
