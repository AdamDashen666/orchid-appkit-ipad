"""在完整包中按版本自动选择原件，离线核对重签件、设备自检报告或单份崩溃报告。"""
import argparse,contextlib,io,json,plistlib,re,stat,sys,zipfile
from pathlib import Path
from compare_signing import compare,snapshot
from verify_components import device_reference,verify as component_check,load as report
from verify_studio_delivery import digest
import device_report
SOURCE=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(SOURCE/'host'),str(SOURCE/'native/swbuild')]
from verify_check import load as load_check,inspect as check
from verify_swbuild import verify_report

ORIGINALS={('MacProbe','1'):'IPA/MacProbe-resign.ipa',
           ('OrchidInk','1'):'Evidence/Ink/Ink-xcode-27/OrchidInk-resign.ipa',
           ('OrchidCheck','1'):'IPA/OrchidCheck-resign.ipa',
           ('OrchidBuild','1'):'IPA/OrchidBuild-resign.ipa',
           ('OrchidForge','2'):'IPA/OrchidForge-resign.ipa',
           ('Orchid','26'):'IPA/Orchid-resign.ipa',
           ('Orchid','27'):'Update/Orchid-0.15.3-resign.ipa'}
class Note(ValueError):pass
def ensure(test,hint):
    if not test:raise Note(hint)

def original(root,product,build):
    ensure(isinstance(product,str) and isinstance(build,str) and (product,build) in ORIGINALS,
           '应用或构建号不在本包内。请保留原始应用名称和构建号。')
    item=ORIGINALS[product,build]
    path=root/item
    matches=[s.split('  ',1)[0] for s in (root/'SHA256SUMS.txt').read_text(encoding='utf8').splitlines()
             if s.endswith('  '+item)]
    ensure(len(matches)==1 and path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(root)
           and digest(path)==matches[0],'完整包里的原件缺失或已更改。请重新解压完整包，保持原件不变。')
    return path,matches[0]

def metadata(path):
    ensure(0<path.stat().st_size<460000000,'文件尺寸超出本实验应用的范围。')
    with zipfile.ZipFile(path) as z:
        files=z.infolist()
        ensure(0<len(files)<600 and len({f.filename.casefold() for f in files})==len(files)
               and all(not stat.S_ISLNK(f.external_attr>>16) and not f.flag_bits&1
                       and f.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)
                       and f.filename==f.orig_filename and not re.search(r'[:\\\x00-\x1f]',f.filename)
                       and not set(f.filename.rstrip('/').split('/'))&{'','.','..'} for f in files)
               and sum(i.file_size for i in files)<440000000,'IPA 目录、文件数或压缩格式不符。')
        info=[f for f in files if re.fullmatch(r'Payload/[^/\\]+\.app/Info\.plist',f.filename)]
        ensure(len(info)==1 and 0<info[0].file_size<=262144,'需要只含一个主应用的设备 IPA。')
        meta=plistlib.loads(z.read(info[0]))
        ensure(type(meta) is dict and meta.get('CFBundleSupportedPlatforms')==['iPhoneOS'],
               '请选择设备版 IPA，模拟器产物不能用于验收。')
        executable=meta.get('CFBundleExecutable')
        if executable=='MacProbe' and (meta.get('CFBundleDisplayName')=='Orchid Ink' or
                                      meta.get('CFBundleIdentifier')=='org.localtest.orchidink'):
            executable='OrchidInk'
        return executable,meta.get('CFBundleVersion')

def package(path,root):
    product,build=metadata(path)
    ref,h=original(root,product,build)
    label=product+' 构建 '+build
    if digest(path)==h:
        return 'original',label+' 与临时签名原件逐字节相同。请用自己的有效身份和适用描述文件重签后再检查。'
    before=snapshot(ref)
    candidate=snapshot(path,True)
    compare(before,candidate)
    extra=sum(len(record['ent'].keys()-old['ent'].keys()) for record,old in zip(candidate,before))
    renamed=before[0]['info']['CFBundleIdentifier']!=candidate[0]['info']['CFBundleIdentifier']
    return 'signed',label+' 有 '+str(len(candidate))+' 个签名映像。代码、资源、依赖和离线签名检查通过。新增权限键 '+str(extra)+' 个，仍需复核。'+(
           '主应用标识符已变化。' if renamed else '主应用标识符与原件相同。')

def self_test(path,root):
    ensure(0<path.stat().st_size<=65536,'只接受 64 KiB 以内的自检报告。')
    def unique(pairs):
        ensure(len(pairs)==len(dict(pairs)),'报告包含重复字段。请使用应用生成的未修改报告。')
        return dict(pairs)
    item=json.loads(path.read_bytes(),object_pairs_hook=unique)
    ensure(isinstance(item,dict),'报告应为单个 JSON 对象。')
    if 'components' in item:
        data=report(path)
        ensure(data.get('target')=='device','不能使用模拟器报告代替实机自检。')
        ref,_=original(root,'Orchid',data.get('build'))
        expected,_=device_reference(ref)
        component_check(data,expected)
        return 'components','Orchid 构建 '+expected['build']+' 自报的 4 个代码段和 132 份规则与设备原件匹配。'
    if 'nested' in item:
        check(load_check(path))
        return 'check','Orchid Check 自报两个框架已执行，触摸次数至少为 3。'
    if 'recorded' in item:
        verify_report(path)
        return 'service','OrchidBuild 自报的构建服务事件顺序及依赖关系通过核对。'
    raise Note('未识别的 JSON。可选 Orchid Check、OrchidBuild 或主编辑器的组件报告。')

def inspect(path,root):
    try:
        ensure(not sys.flags.optimize,'请使用普通 Python 模式，关闭 -O 或 -OO。')
        ensure(path.is_file() and not path.is_symlink() and not getattr(path.lstat(),'st_file_attributes',0)&0x400,
               '文件不存在或不是普通本地文件。请先将文件下载到本地。')
        kind=path.suffix.lower()
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            if kind=='.ipa':return package(path,root)
            if kind=='.json':return self_test(path,root)
            if kind=='.ips':
                result=device_report.read(path)
                return 'triage','日志初步分类为 '+result['kind']+'。'+result['nextCheck']
            raise Note('当前仅接收原始或重签的应用 IPA、JSON 自检和 IPS 崩溃报告。')
    except Note as error:return 'review',str(error)
    except Exception as error:
        # Never return exception text, file names, app identifiers, profile fields or snippets of external data.
        reason=str(error).lower()
        if 'openssl' in reason:return 'review','核对签名需要 OpenSSL。请确认 OpenSSL 或 Git for Windows 可用。'
        if 'framework' in reason:return 'review','请检查内嵌框架是否齐全，并与主程序一起签名。'
        if 'profile' in reason or 'certificate' in reason:
            return 'review','请复查描述文件、应用标识符、证书及其有效期。'
        if 'tap' in reason:return 'review','请在小包中完成至少三次触摸测试，再使用最新的报告。'
        if path.suffix.lower()=='.ipa':
            return 'review','重签件校验未通过。请核对应用版本、嵌套签名和资源。详细检查见安装指南。'
        return 'review','报告未通过校验。请确认来自正确的设备版和构建号，且测试已完成。'

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('files',nargs='+',type=Path,help='要检查的本地文件，可以指定多个')
    args=parser.parse_args()
    status=0
    for i,path in enumerate(args.files,1):
        kind,text=inspect(path,SOURCE.parent)
        print(f'[{i}] {text}')
        if kind=='review':status=2
        elif kind in ('triage','original') and status==0:status=1
    print('仅在本机读取。未验证 Apple 信任、撤销状态、设备资格、安装结果或实机运行。')
    return status

if __name__=='__main__':sys.exit(main())
