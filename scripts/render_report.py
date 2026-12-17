"""Generate a self-contained Chinese review from the measured results. No outside assets."""
import argparse,base64,csv,html,hashlib,json,plistlib,zipfile
from collections import Counter
from pathlib import Path
from verify_components import device_reference

def ensure(value,why):
    if not value:raise ValueError(why)
def rows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def image(path):
    b=path.read_bytes()
    ensure(b.startswith(b'\x89PNG\r\n\x1a\n') and len(b)<2200000,'invalid screenshot')
    return 'data:image/png;base64,'+base64.b64encode(b).decode()
def escaped(v):return html.escape(str(v),quote=True)
def jsondata(x):
    return json.dumps(x,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c').replace('&',r'\u0026')

def render(root,output):
    evidence=root/'Evidence'
    host=evidence/'Xcode/Results'
    original=rows(host/'dependencies.csv')
    loads=rows(evidence/'ClosureLoads/load.csv')
    methods=rows(evidence/'Messages/Messages-xcode-27/messages.csv')
    desktop=rows(host/'desktop.csv')
    installs=rows(host/'install.csv')
    reports=rows(host/'processes.csv')
    links=rows(evidence/'Bindings/results.csv')
    providers=rows(evidence/'Providers/results.csv')
    processes=rows(evidence/'Processes/results.csv')
    editor=evidence/'Editor'
    with zipfile.ZipFile(root/'IPA/Orchid-resign.ipa') as z:
        product=plistlib.loads(z.read('Payload/Orchid.app/Info.plist'))
    signature=hashlib.sha256((root/'IPA/Orchid-resign.ipa').read_bytes()).hexdigest()
    reference,_=device_reference(root/'IPA/Orchid-resign.ipa')
    update=None
    foot=extra=label=method_note=''
    new_ipa=root/'Update/Orchid-0.15.3-resign.ipa'
    if new_ipa.is_file():
        update,_=device_reference(new_ipa)
        ensure(update['build']=='27' and reference['build']=='26' and update['specs']==reference['specs'] and
               update['components']['AppKitShim']!=reference['components']['AppKitShim'],'wrong update')
        u=evidence/'Update'
        newer=rows(u/'Messages-xcode-27/messages.csv')
        ensure(len(newer)==len(methods)==304,'incomplete method comparison')
        changed=[(a,b) for a,b in zip(methods,newer) if a!=b]
        ensure(len(changed)==1,'unexpected number of changes')
        a,b=changed[0]
        ensure((a['receiver'],a['method'],a['status'],a['sim'])==('NSAlert','-setAlertStyle:','different','v @ : q') and
               b==dict(a,status='same',sim='v @ : Q') and sum(i['status']=='same' for i in newer)==174,
               'unexpected NSAlert comparison')
        ensure((u/'Editor/console-tests.txt').read_text().strip()=='CONSOLE_DIAGNOSTICS_PASS 30' and
               'ORCHID_PULSE_CONSOLE_PASS' in (u/'Editor/ui.log').read_text(encoding='utf8'),'missing console tests')
        extra='Orchid 0.15.3　/　Build 27　·　基准 '
        label=' 和 27'
        method_note='在构建 27 的 27.2 模拟器复测中，只有此项改为 Q。编码相同的项目增至 174 项，缺类和缺方法的数量不变。'
        h=hashlib.sha256(new_ipa.read_bytes()).hexdigest()
        foot='<p class="tiny">更新包 <code>Orchid-0.15.3-resign.ipa</code> 的 SHA-256　<code>'+h+'</code></p>'
    checker=Path(__file__).with_name('local_review.js').read_text(encoding='utf8')
    ensure('</script' not in checker.lower() and reference['build']==product['CFBundleVersion'],'invalid offline check')
    confirmations=[editor,*sorted(evidence.glob('Retest-*'))]
    profiles=[json.loads((q/'selected.json').read_bytes()) for q in confirmations]
    systems=sorted({v['runtime'] for v in profiles},key=lambda v:tuple(map(int,v.split('.'))))
    transfers=sorted({json.loads((p/'selected.json').read_bytes())['platform']
                      for p in (evidence/'Imports').glob('Import-*')})
    ensure(len(original)==6 and len(desktop)==6 and all(r['guiProgram']==r['cliProgram']=='Total: 42 km' for r in desktop),
           'desktop reports missing')
    ensure(len(installs)==18 and sum(r['case']=='stock' for r in installs)==6 and
           all(v['install']=='1' and v['launch']=='1' for v in installs if v['case']=='stock') and
           len(reports)==2 and all(r['status']=='134' for r in reports),'unexpected entry controls')
    ensure(len(loads)==78 and len({i['path'] for i in loads})==78 and not any(i['opened']=='True' for i in loads)
           and Counter(r['result'] for r in loads)=={'architecture':2,'platform':76},'different full sweep')
    paths={r['path']:r for r in rows(evidence/'Routes/routes.csv') if r['version']=='27.3'}
    ensure(len(paths)==79 and len({r['image'] for r in paths.values()})==79,'ambiguous short display names')
    def names(data):
        return ' → '.join(p.rsplit('/',1)[-1] for p in data.split(' > ')) if data else ''
    for item in loads:
        r=paths[item['path']]
        ensure(r['hash']==item['sha256'] and r['loadResult']==item['result'] and r['ideRoute'],'different graph')
        item.update(launcher=names(r['launcherRoute']),ide=names(r['ideRoute']),direct=r['direct'],
                    absent=r['absentPairs'],through=r['ideThrough'],both=str(bool(r['launcherRoute'])),
                    principalOnly=str(not r['launcherRoute']),noDirectGap=r['noDirectGap'],noWalkGap=r['noWalkGap'],
                    walk=r['walkImages'],other=r['otherProvider'],unmatched=r['unmatchedPaths'])
    ensure(sum(i['both']=='True' for i in loads)==2,'unexpected shared paths')
    ensure(sum(i['noDirectGap']=='True' for i in loads)==39 and
           sum(i['noWalkGap']=='True' for i in loads)==26,'different matched subset')
    for item in loads:item.update(strongPath='True')
    principal_rows=''
    class_file=evidence/'Principal/classes.csv'
    if class_file.is_file():
        classes=rows(class_file)
        versions_seen=[s for s in classes if s['client']=='paired']
        ensure(len(classes)==12 and [s['version'] for s in versions_seen]==[s['version']for s in original],
               'unexpected principal versions')
        for m in versions_seen:
            ensure(m['registeredAtPreflight']=='False' and m['matchedImage']=='True'
                   and m['registered']=='True' and m['simPrincipal']=='False','different class registration')
            cells=[m['version'],m['static'],m['mapped'],m['extra'],m['missing'],'已注册','未注册']
            principal_rows+='<tr>'+''.join('<td>'+escaped(cell)+'</td>' for cell in cells)+'</tr>'
    additional=''
    headline='先校对 79 个包内映像的路径和摘要，再排除主程序。'
    combined=evidence/'Principal/combined.csv'
    if combined.is_file():
        compared=rows(combined)
        ensure(len(compared)==84 and len(set(r['path'] for r in compared))==84 and
               all(all(r[k]==v for k,v in i.items() if k in r) and r['group']=='static'
                   for r,i in zip(compared,loads)),'different strong mappings')
        for item in compared[78:]:
            ensure(item['group']=='additional' and item['opened']=='False' and item['referrers']
                   and item['result'] in ('platform','architecture'),'unexpected additional load')
            item['additional']='True'
            item['shortRefs']='、'.join(v.rsplit('/',1)[-1] for v in item['referrers'].split(' | '))
            loads.append(item)
        headline='静态分析列出 78 个包内库。Mac 客户端打开 IDEKit 时另外载入了 6 个有可选引用的库。'
        additional='<option value="additional">另载入的可选库 · 6</option>'
    ensure(len({d['image'] for d in loads})==len(loads),'duplicate display name')
    activity=evidence/'Active'
    entries=json.loads((activity/'Control-xcode-27/activity.json').read_bytes())['entries']
    records=rows(activity/'active.csv')
    counts_gui=json.loads((activity/'counts.json').read_bytes())
    ensure(len(records)==counts_gui['active']==372 and counts_gui['frames']==[366,366,366,372] and
           counts_gui['imports']==1027 and counts_gui['newRequired']==492,'wrong GUI activity')
    applied={r['path']:r for r in loads}
    active_links=activity/'Bindings'
    live_note=''
    symbol_sources={}
    if (active_links/'results.csv').is_file():
        sample=rows(active_links/'libraries.csv')
        ensure(len(sample)==9 and all(r['path'] not in applied for r in sample),'wrong GUI subset')
        applied.update({r['path']:r for r in sample})
        table={r['scope']:r for r in rows(active_links/'results.csv') if r['target']=='iphonesimulator'}
        result=table['GUI-Build-AppKit']
        symbol_sources={r['symbol']:r['provider'] for r in rows(active_links/'symbols.csv')}
        ensure(len(symbol_sources)==int(result['required']) and
               sum(bool(v) for v in symbol_sources.values())==int(result['withEditor']),'wrong GUI resolution')
        live_note=('用构建 27 的适配层和模拟器系统做实际链接，其中 '+escaped(result['withEditor'])+
            ' 个名称可解析，'+escaped(result['unresolved'])+' 个仍然缺失。展开条目可查看模拟器中的地址来源。')
    gui=[]
    for r in sorted(records,key=lambda t:(-int(t['additional']),-int(t['appkit']),t['path'])):
        path=r['path']
        orig=entries[path]
        ensure(r['sha256']==orig['sha'] and int(r['appkit'])==len(orig['appkit']),'GUI import mismatch')
        status='untested'
        if path in applied:
            evidence_row=applied[path]
            ensure(evidence_row['sha256']==orig['sha'],'GUI loader mismatch')
            status=evidence_row['result']
        available=sum(bool(symbol_sources.get(sym)) for sym in orig['appkit'])
        gui.append(dict(name=path.rsplit('/',1)[-1],path=path,arch=r['arch'],sha=r['sha256'],resolved=available,
                 origin=r['group'],platforms=r['platforms'],symbols=orig['appkit'],extra=r['additional'],
                 late=str(r['source']=='False'),dual=str(r['platforms']=='1 6'),tested=str(path in applied),
                 result=status))
    ensure(sum(r['tested']=='True' for r in gui)==len(applied) and
           sum(r['late']=='True' for r in gui)==6,'unmatched GUI references')
    reasons=Counter(r['result'] for r in loads)
    ensure(len(methods)==304,'expected the reviewed method sample')
    earlier=rows(evidence/'Messages/Messages-macos-26/messages.csv')
    ensure(len(earlier)==len(methods),'incomplete second method sample')
    changed=[]
    for a,b in zip(methods,earlier):
        fields={k for k in a if a[k]!=b[k]}
        ensure(fields<={'IDEKit','Xcode'},'method lookup or encoding changed across the two samples')
        changed.extend((k,a['receiver'],a['method']) for k in fields)
        a.update(Xcode26=b['Xcode'],IDEKit26=b['IDEKit'],changed=str(bool(fields)))
    ensure(len(changed)==5 and sum(k=='Xcode' for k,_,_ in changed)==2,'new differences in selector strings')
    versions=[]
    for v in original:
        row=next(r for r in installs if r['version']==v['version'] and r['case']=='stock')
        versions.append('<tr>'+''.join('<td>'+escaped(n)+'</td>' for n in [v['version'],row['simulator'],
            v['images'],v['edges'],v['absolute'],v['appkitStrong'],v['strongUnmatchedAnySDK']])+'</tr>')
    counts=Counter(s['status'] for s in methods)
    overlap={s['method'][1:] for s in methods if s['Xcode']=='True'}
    ensure(overlap=={'sharedApplication','setActivationPolicy:','setMessageText:','setInformativeText:','runModal'},
           'different selector sample')
    diff=[(s['receiver'],s['method'],s['mac'],s['sim']) for s in methods if s['status']=='different']
    ensure(diff==[('NSAlert','-setAlertStyle:','v @ : Q','v @ : q')],'different method-encoding result')
    item,=[r for r in providers if r['version']=='27.3']
    ensure(len(providers)==6 and item['direct']==item['exported']==item['pairedSame']=='True' and
           item['opened']==item['simulatorOpened']=='False' and item['simulatorCause']=='architecture'
           and item['dependency']=='DVTSystemPrerequisites','provider observation mismatch')
    ensure(len(processes)==6 and all(r['caller']==r['xpcServer'] and r['xpcReply']=='42' for r in processes),
           'missing process controls')
    statuses={'returned-42':'返回 42','signal':'被信号中止','rejected':'创建被拒绝',
              'wait-error':'等待出错','timed-out':'等待超时'}
    process_rows=[]
    for r in processes:
        kind='Mac' if r['platform']=='MACOS' else 'M4 模拟器'
        cells=[kind+' '+r['system'],r['xcode'],r['caller'],r['xpcServer'],r['child'] or '—',statuses[r['outcome']]]
        process_rows.append('<tr>'+''.join('<td>'+escaped(s)+'</td>' for s in cells)+'</tr>')
    summary={r['scope']:r for r in links if r['target']=='iphonesimulator'}
    launcher=summary['Launcher']
    appkit=summary['Startup-AppKit']
    ensure(launcher['version']=='27.3' and int(appkit['required'])==535,'incorrect link study')
    data=json.loads((evidence/'Bindings/bindings.json').read_bytes())
    ensure(data['packages']['iphoneos']['archive']==signature and
           data['packages']['iphoneos']['build']==product['CFBundleVersion'],'another editor was used')
    tar=data['packages']['iphonesimulator']['archive']
    for target in ['macos-26','xcode-27']:
        metadata=json.loads((evidence/'Messages'/('Messages-'+target)/'messages.json').read_bytes())
        ensure(metadata['editorRun']==data['run'] and metadata['tar']==tar,'incorrect method evidence')
        ensure((metadata['version'],metadata['device']['platform'])==
               (('26.6','26.5') if target=='macos-26' else ('27.3','27.2')),'wrong comparison platform')
    ensure(systems==['18.5','26.2','26.5','27.2'] and transfers==['26.2','26.5','27.2'],'partial runtime coverage')
    for folder in (evidence/'Imports').glob('Import-*'):
        ensure(('HANDOFF_SAME_EDITOR '+product['CFBundleVersion']+' '+tar) in
               (folder/'handoff.log').read_text(encoding='utf8').splitlines(),'incorrect test archive')
        ensure((folder/'Orchard-01.ipa').read_bytes()==(editor/'Orchard-03.ipa').read_bytes(),
               'Field Notes differs from edited Orchard')
    exports=[]
    for key,title in [('Orchard-01.ipa','Orchard 原始示例，初值 42 km'),
                      ('Orchard-03.ipa','Field Notes 或 Orchard 加 3，初值 45 km'),
                      ('Pulse-01.ipa','Pulse 多文件示例'),('TrailStats-01.wasm','TrailStats 命令行示例')]:
        raw=(editor/key).read_bytes()
        ensure(all((folder/key).read_bytes()==raw for folder in confirmations),'different reference sample')
        exports.append(dict(name=title,ext=Path(key).suffix,size=len(raw),sha=hashlib.sha256(raw).hexdigest()))
    ensure(len({e['sha'] for e in exports})==4 and max(e['size'] for e in exports)<=8388608,'different export set')
    matched=[]
    for name,stem in [('OrchardSwift','Orchard-01'),('Updated','Orchard-03'),('PulseSwift','Pulse-01')]:
        pair=[]
        for platform,ending,raw_extension in [('device','.ipa','-lld.ipa'),('sim','.sim.zip','.sim.zip')]:
            primary=(editor/(stem+ending)).read_bytes()
            cross=evidence/'NativeMatch/Windows-products'/platform/(name+raw_extension)
            ensure(primary==cross.read_bytes(),'Windows did not reproduce the export')
            if update:ensure(primary==(u/'Editor'/(stem+ending)).read_bytes(),'changed export in build 27')
            pair.append(hashlib.sha256(primary).hexdigest())
        details='<details class="details"><summary>'+stem+'</summary>'
        details+=''.join('<div>'+kind+'<br><code>'+value+'</code></div>' for kind,value in zip(('设备','模拟器'),pair))
        matched.append('<tr><td>'+details+'</details></td><td><code>'+pair[0][:12]+'</code></td><td><code>'+
                       pair[1][:12]+'</code></td><td class="ok">两份都一致</td></tr>')
    ensure(all((p/'simulator-sha256.txt').read_bytes()==(editor/'simulator-sha256.txt').read_bytes()
               for p in confirmations),'different repeat binaries')
    ensure((editor/'Components.png').is_file() and (editor/'Keep-Changes.png').is_file(),'missing UI checks')
    ensure(sum(counts[k] for k in ('same','different','noClass','noMethod'))==len(methods),'unknown method status')
    counts2=Counter(r['status'] for r in methods if r['Xcode']=='True')
    ensure(sum(counts2.values())==7 and sum(r['method']=='-runModal' and r['Xcode']=='True' for r in methods)==3,
           'changed selector sample counts')
    gallery=[('File-Tree','文件与源码','在本地项目树中浏览并筛选文件'),
             ('Member-WASI','工程运行','用本机 Swift/WASI 编译并执行命令行示例'),
             ('Pulse-Project','多文件打包','汇总 Swift、Objective-C 与 C 源码，生成独立 IPA'),
             ('Updated-52','独立应用','由测试主机安装模拟器产物，编辑器外点击后显示 52')]
    if (editor/'Keep-Changes.png').exists():gallery.append(('Keep-Changes','编辑保护','未保存时保留当前内容，只有明确选择才写入新副本'))
    if (editor/'Components.png').exists():gallery.append(('Components','组件检查','显示三套内嵌框架的加载结果及构建规则数'))
    photo_source=evidence/'Update/Editor' if update else editor
    photo_picker=evidence/('Update/Import-xcode-27' if update else 'Imports/Import-xcode-27')
    photos=[{'name':n,'caption':c,'img':image(photo_source/(f+'.png'))} for f,n,c in gallery]
    transfer_photos=[
        ('Source-browser','选取外部文件','在“我的 iPad”选择 DailyMeasure.swift 或 Field Notes 文件夹'),
        ('Source-reopened','重新打开副本','左侧可见两个导入目录，脚本已改成 7 × 8 并保存'),
        ('Project-built','打包工程','按工程目标选择两份源码，构建记录列出导出的 Orchard-01.ipa'),
        ('Updated-52','运行模拟器应用','Mac 安装模拟器产物，点一次加号，数值从 45 变成 52 km')]
    def sequence(folder,items):
        out=[]
        for i,(file,title,caption) in enumerate(items,1):
            uri=image(folder/(file+'.png'))
            out.append('<figure><button type="button" aria-label="放大%s"><img src="%s" alt="%s"></button>'
                       '<figcaption><b>%02d　%s</b>%s</figcaption></figure>'%
                       (escaped(title),uri,escaped(caption),i,escaped(title),escaped(caption)))
        return ''.join(out)
    ink=json.loads((evidence/'Ink/result.json').read_bytes())
    ink_root=evidence/'Ink/Ink-xcode-27'
    ink_originals={}
    for key in ['Ink-steps.json','Ink-42.json','Ink-42.rgba','Ink-49.json','Ink-49.rgba']:
        raw=b'[42,49,42]' if key=='Ink-steps.json' else (ink_root/'desktop'/key).read_bytes()
        ensure(raw==(ink_root/'mobile'/key).read_bytes(),'Ink reference bytes differ')
        ink_originals[key]=dict(size=len(raw),sha=hashlib.sha256(raw).hexdigest())
    ensure(ink['testedMethods']==28 and set(ink['frames'])=={'42','49'} and
           sorted(ink['references'].values())==[33,40,41,41],'unexpected Ink comparison')
    ink_photos=[('Ink-start','起点 · 42 km','三个路标。首帧由 Mac 客户端的原始绘图函数生成。'),
                ('Ink-advance','前进 · 49 km','轻点“增加 7 km”，多出一段曲线和第四个路标。'),
                ('Ink-reset','复位 · 42 km','轻点“复位”，重绘原先的三处路标。')]
    tx=json.loads((editor/'studio-events.json').read_bytes())
    ensure(len(tx)==6 and [bool(i['completed']) for i in tx]==[True,True,False,True,True,True],'unexpected build trace')
    plan=json.loads((editor/'service-studio.json').read_bytes())['device']
    lines=[]
    for i,item in enumerate(tx):
        outcome='按预期停止' if not item['completed'] else '生成双平台产物'
        reason=['示例源码','按工程目标构建','故意写入类型错误','修正计算公式','含同步文件夹','从工作区再构建'][i]
        lines.append('<tr><td>%02d</td><td>%s</td><td>%s</td><td>%d</td><td class="%s">%s</td></tr>'%
            (i+1,escaped(item['product']),reason,len(item['paths']),'ok' if item['completed'] else 'stop',outcome))
    values={'VERSION':escaped(product['CFBundleShortVersionString']),'BUILD':escaped(product['CFBundleVersion']),
        'LIBRARYCOUNT':str(len(loads)),'SAMPLING':headline,'OPTIONAL':additional,'PRINCIPALS':principal_rows,
        'GUIOPEN':str(sum(m['opened']=='True' for m in applied.values())),
        'NEWSCREEN':('编辑器截图取自构建 27。' if update else '编辑器截图取自构建 26。'),
        'PLATFORMCOUNT':str(reasons['platform']),'ARCHCOUNT':str(reasons['architecture']),
        'VERSIONS':''.join(versions),'TX':''.join(lines),'SHA':signature,'SDK':escaped(plan['sdk']),
        'PROCESSES':''.join(process_rows),'SPELLINGS':str(len(overlap)),
        'NATIVE':''.join(matched),
        'IMPORTPHOTOS':sequence(photo_picker,transfer_photos),
        'INKPHOTOS':sequence(ink_root,ink_photos),'INKORIGINALS':jsondata(ink_originals),
        'INKCHANGES':format(ink['changedPixels'],',d'),
        'INKSYSTEM':escaped(ink['simulator']['device']+' · '+ink['simulator']['platform']),
        'LAUNCHER':launcher['required'],'HAS_LAUNCHER':launcher['withEditor'],
        'APPKIT_AVAILABLE':appkit['withEditor'],'APPKIT_MISSING':appkit['unresolved'],
        'ACCEPTED':str(sum(r['preflight']=='True' for r in loads)),'SHAPES':str(counts['same']),
        'NOMETHOD':str(counts['noMethod']),'NOCLASS':str(counts['noClass']),'DIFF':str(counts['different']),
        'SAMPLES':str(sum(counts2.values())),'SYSTEMS':'、'.join(map(escaped,systems)),'TRANSFERS':'、'.join(map(escaped,transfers)),
        'PHOTO':photos[0]['img'],'PHOTOS':jsondata([{**p,'img':p['img'] if i else None} for i,p in enumerate(photos)]),
        'LOADS':jsondata(loads),'METHODS':jsondata(methods),'GUI':jsondata(gui),
        'GUINOTE':live_note,'SYMSOURCES':jsondata(symbol_sources),
        'TESTEDGUI':str(len(applied)), 'UNTESTEDGUI':str(len(gui)-len(applied)),
        'CHECKSCRIPT':checker,'REFERENCE':jsondata(reference),'EXPORTS':jsondata(exports),
        'UPDATEVERSION':extra,'UPDATELABEL':label,'METHODUPDATE':method_note,'UPDATEFOOTER':foot,'UPDATEREF':jsondata(update)}
    page=Path(__file__).with_name('report.html').read_text(encoding='utf8')
    for key,value in values.items():
        token='@@'+key+'@@'
        ensure(token in page,'unused token '+key)
        page=page.replace(token,value)
    ensure('@@' not in page,'unknown token')
    output.write_text(page,encoding='utf8',newline='\n')
    print('OFFLINE_REPORT',output.name,len(loads),dict(counts),len(photos),systems,transfers)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    render(a.root,a.output)
