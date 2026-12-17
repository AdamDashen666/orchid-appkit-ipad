"""Compare the Windows experiments, their Mac UI checks and the embedded compiler's examples.
The two local columns are a record. Use --first and --second on fresh builds to repeat the comparison.
"""
from pathlib import Path
import argparse,hashlib,json,zipfile
from windows_pair import check,digest,require
from check_export import check_export

def read(file):return json.loads(file.read_bytes())
def verify(root,editor,emulate=False,first=None,second=None,matching=False):
    products=root/'Windows-products'
    host=root/'Windows-mac-tests'
    runs=[first,second]
    selected=read(host/'selected.json')
    require('iPad Pro' in selected['device'] and 'M4' in selected['device'] and selected['runtime']=='26.2','M4 test missing')
    check(products,host,emulate=emulate,read_only=True)
    table={}
    for sub in ('device','sim'):
        for p in sorted((products/sub).iterdir()):
            require(p.suffix in ('.ipa','.zip','.json') and p.is_file(),'unexpected Windows product')
            rel=p.relative_to(products)
            row={'actions':digest(p)}
            if all(runs):
                row.update(first=digest(first/rel),second=digest(second/rel))
            table[rel.as_posix()]=row
    require(len(table)==14,'expected eight device packages, four simulator archives and two inventories')
    saved=root/'comparison.json'
    if all(runs):
        for run in runs:check(run,original=products,identical=True,read_only=True)
        require(all(len(set(row.values()))==1 for row in table.values()),'different files in independently built sets')
        if not saved.exists():saved.write_text(json.dumps(table,indent=2,sort_keys=True)+'\n',encoding='utf-8',newline='\n')
        require(table==read(saved),'new build does not match the existing record')
    log=read(saved)
    require(set(log)==set(table) and all(log[k]==dict.fromkeys(('actions','first','second'),v['actions']) for k,v in table.items()),
            'Windows builds diverged')
    for n in ['one','two']:
        text=(root/('build-'+n+'.log')).read_text(encoding='utf8')
        linker='EDITOR_LINKER_PASS LLD 21.1.6' if matching else 'LLD 23.1.5'
        require('Swift version 6.3.2' in text and 'clang version 21.1.6' in text and linker in text and
                'WINDOWS_BUILD_PAIR_PASS 4 apps x 2 platforms' in text,'incomplete Windows transcript')
        if matching:
            require('WINDOWS_EDITOR_MATCH 6' in text and 'WINDOWS_LEAF_PASS 108' in text and
                    text.count('WINDOWS_EDITOR_RAW_PASS ')==6,'missing editor comparison')
    def template(project,member):
        with zipfile.ZipFile(editor/(project+'-project.zip')) as f:
            return hashlib.sha256(f.read(project+'/'+member)).hexdigest()
    score=template('Orchard','Score.swift')
    window=template('Orchard','Window.m')
    examples={'OrchardSwift':{'ScoreStandard.swift':score,'WindowInteractive.m':window},
              'Updated':{'Updated.swift':digest(editor/'Updated.swift'),'WindowInteractive.m':window},
              'PulseSwift':{Path(k).name:template('Pulse','Sources/'+k) for k in
                   ['Support/Controls.m','Support/Canvas.swift','Support/Progress.c','Water.swift']}}
    base=Path(__file__).resolve().parent
    for r in read(products/'device/build.json'):
        for name,value in r['inputs'].items():
            path,=[p for p in base.rglob(name) if p.is_file()]
            require(digest(path)==value,'wrong example source '+name)
        if r['case'] in examples:require(r['inputs']==examples[r['case']],'different embedded inputs')
    print('WINDOWS_BUILD_RECORD_PASS',len(table)-2,'archives and two manifests across three builds')
    if matching:
        from editor_hashes import check as same
        same(products,[editor])
    if not emulate:return
    from arm64_math import check as execute
    observed=read(products/'arm64-math.json')
    compared=[]
    for sub,ext in [('device','.ipa'),('sim','.sim.zip')]:
        rows=read(products/sub/'build.json')
        for name,stem in [('OrchardSwift','Orchard-01'),('Updated','Orchard-03'),('PulseSwift','Pulse-01')]:
            item,=[r for r in rows if r['case']==name]
            pkg=editor/(stem+ext)
            here=execute(pkg,item['product'],name=='Updated')
            other,=[r for r in observed if r['case']==name and r['platform']==here['platform'] and 'resign' not in r['package']]
            require(here['symbol']==other['symbol'] and here['cases']==other['cases'],'different arithmetic')
            text=check_export(pkg,sub=='sim',item['product'])
            summary=dict(target=sub,case=name,examples=len(here['cases']),embeddedBody=here['sha256'],
                   windowsBody=other['sha256'],sameBody=here['sha256']==other['sha256'],sameText=text==item['text'])
            compared.append(summary)
            print('WINDOWS_EMBEDDED_TEST',json.dumps(summary,sort_keys=True))
    if matching:require(len(compared)==6 and all(t['sameText'] and t['sameBody'] for t in compared),'different program text')
    print('WINDOWS_EMBEDDED_ARITHMETIC_PASS',sum(t['examples'] for t in compared),'comparisons, matching function bytes',
          sum(t['sameBody'] for t in compared),'matching full text sections',sum(t['sameText'] for t in compared))

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('editor',type=Path)
    cli.add_argument('--emulate',action='store_true')
    cli.add_argument('--matching',action='store_true')
    cli.add_argument('--first',type=Path)
    cli.add_argument('--second',type=Path)
    args=cli.parse_args()
    if bool(args.first)!=bool(args.second):cli.error('supply both independent builds')
    verify(**vars(args))
