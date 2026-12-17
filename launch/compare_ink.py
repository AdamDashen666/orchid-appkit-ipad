"""只在本机比对 Orchid Ink 的文稿，包括两帧 RGBA、路径、粘贴板、方法类型与操作顺序。"""
import argparse, hashlib, json, stat, sys
from pathlib import Path

BYTES=800*336*4
class Difference(Exception):pass

def need(ok,why):
    if not ok:raise Difference(why)

def read(folder,name,limit):
    p=folder/name
    try:
        s=p.lstat()
        need(stat.S_ISREG(s.st_mode) and not getattr(s,'st_file_attributes',0)&0x400 and
             p.resolve().parent==folder.resolve(),'需要普通文件 '+name)
        need(0<s.st_size<=limit,'文件尺寸不符 '+name)
        with p.open('rb') as f:
            result=f.read(limit+1)
        need(len(result)==s.st_size,'读取期间文件变化 '+name)
        return result
    except OSError as e:raise Difference('文件缺失或无法读取 '+name) from e

def parse(raw,name):
    def properties(items):
        obj=dict(items)
        need(len(obj)==len(items),'重复字段 '+name)
        return obj
    try:
        value=json.loads(raw,object_pairs_hook=properties)
        return json.dumps(value,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False)
    except (ValueError,RecursionError) as e:raise Difference('无效的记录 '+name) from e

def compare(folder,reference):
    step='Ink-steps.json'
    need(parse(read(folder,step,512),step)=='[42,49,42]',
         '请重新打开 Orchid Ink，仅点一次“增加 7 km”，再点一次“复位”，重新复制文稿。')
    lines=[]
    for km in (42,49):
        name=f'Ink-{km}.json'
        need(parse(read(folder,name,32768),name)==parse(read(reference,name,32768),name),
             f'{km} km 的图形、类型或粘贴板记录与 Mac 对照不同。')
        name=f'Ink-{km}.rgba'
        a,b=[read(location,name,BYTES) for location in [folder,reference]]
        need(len(a)==len(b)==BYTES,'图像不完整 '+name)
        if a!=b:
            count=sum(a[i:i+4]!=b[i:i+4] for i in range(0,BYTES,4))
            raise Difference(f'{km} km 有 {count} 个像素与 Mac 对照不同。请保留原始文稿。')
        lines.append(f'{km} km　路径、类型与独立粘贴板记录一致。图像 SHA-256 {hashlib.sha256(a).hexdigest()}')
    return lines

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path,help='从“文件”复制的 Orchid Ink 文稿文件夹')
    root=Path(__file__).resolve().parents[2]
    p.add_argument('--reference',type=Path,default=root/'Evidence/Ink/Ink-xcode-27/desktop',
                   help='可选，自行采集的 Mac 原版程序输出目录')
    args=p.parse_args()
    try:
        for line in compare(args.folder,args.reference):print(line)
        print('两帧共 537,600 个像素与 Mac 对照一致。操作顺序 42 → 49 → 42。')
        print('此结果只表示提供的文稿一致，无法判断设备来源、签名或系统信任状态。')
    except Difference as e:
        print('请检查文稿。'+str(e),file=sys.stderr)
        sys.exit(1)
