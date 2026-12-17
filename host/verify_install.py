"""Independently check fresh simulator install, registration, launch and extension controls.
This tool never runs the application under test. The input is a folder of saved reports.
"""
from pathlib import Path
import argparse, csv, hashlib, json, re

VERSIONS = ('16.4', '26.3', '26.6', '27.1', '27.2')
TESTED_INSTALL_VERSIONS = VERSIONS + ('27.3',)
STOCK = 'com.apple.dt.Xcode'
PROBE = 'org.localtest.macprobe'
MISMATCH = ('identifier prefix', 'Mismatched bundle IDs.')

def require(ok, message):
    if not ok:
        raise ValueError(message)

def sha(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value)

def verify_result(row, name, positive=True):
    require(row['id'] == name, 'incorrect application identity')
    install, launch = row['install'], row['launch']
    for r in (install, launch, row['beforeLaunch'], row['afterLaunch']):
        require(type(r['status']) is int and r['status'] >= 0 and r['status'] != 124, 'timeout or signal')
        require(r['seconds'] >= 0 and isinstance(r['message'],str), 'invalid command transcript')
    for r in (row['beforeLaunch'], row['afterLaunch']):
        require(all(type(r[key]) is bool for key in ('directory', 'rootExecutable', 'desktopExecutable')), 'incomplete bundle checks')
        require(r['directory'] or not (r['rootExecutable'] or r['desktopExecutable']), 'file outside the bundle')
    require('--stderr=' not in launch['message'], 'option passed as identifier')
    match = re.search(re.escape(name)+r':\s+([1-9][0-9]*)\b', launch['message'])
    require(bool(match) == (launch['status'] == 0), 'inconsistent launch response')
    samples = row['observations']
    require([s['afterSeconds'] for s in samples] == ([1,6,12] if match else [1]), 'incomplete process sampling')
    require([s['delta'] for s in samples] == ([1,5,6] if match else [1]), 'incorrect polling intervals')
    require(all(('processNamed' in s)==bool(match) for s in samples), 'process observation without PID')
    if positive and name == PROBE and not install['status']:
        require(match and row['windowCallback'] and row['beforeLaunch']['rootExecutable'], 'failed positive control')
        require(row['afterLaunch']['rootExecutable'] and samples[-1]['processNamed'], 'positive control did not persist')
    return dict(install=install['status'], container=row['beforeLaunch']['status'],
                rootExecutable=row['beforeLaunch']['rootExecutable'], macExecutable=row['beforeLaunch']['desktopExecutable'],
                launch=launch['status'], namedProcess=''.join('Y' if s['processNamed'] else 'N' for s in samples if 'processNamed' in s) or '-',
                windowCallback=row.get('windowCallback','not instrumented'))

def verify_install(d):
    require(d['version'] in TESTED_INSTALL_VERSIONS and 'iPad Pro' in d['device'] and '(M4)' in d['device'], 'unexpected fixture')
    require(d['platforms']==['MacOSX'] and 'arm64' in d['archs'] and d['principalClass']=='IDEApplication' and d['mainNib']=='MainMenu', 'stock Mac metadata')
    require(sha(d['initialSHA256']) and d['initialSHA256']==d['finalSHA256'], 'stock executable changed')
    rows=[]
    for k,name in [('probe',PROBE),('desktop','org.localtest.unconverted'),('stock',STOCK)]:
        r=d[k]
        result=verify_result(r,name)
        if k=='probe':
            require(result['install']==0 and result['launch']==0, 'no live control')
        if k=='stock':
            msg=r['install']['message']
            require(result['install']!=0 and 'DVTFeedbackReportingDiagnosticExtension.appex' in msg and 'identifier prefix' in msg and (STOCK+'.') in msg, 'different installation result, examine manually')
            require(result['launch']==1 and 'NotFound' in r['launch']['message'] and 'unknown to FrontBoard' in r['launch']['message'],
                    'unexpected stock launch outcome, review this result')
            for key in ('beforeLaunch','afterLaunch'):
                state=r[key]
                require(not state['rootExecutable'] and not state['desktopExecutable'],'stock executable present')
                require((state['status'],state['directory'])==((2,False) if d['platform']=='27.2' else (0,True)),
                        'different container behavior, manual review necessary')
        if k=='desktop':
            require(not r['windowCallback'],'desktop window reported')
            if d['platform']=='27.2':
                require(result['install']==4 and result['launch']!=0 and '[macOS, arm64]' in r['install']['message']
                        and 'iOS-simulator' in r['install']['message'],'expected incompatible platform message')
            else:
                require(result['install']==result['launch']==0 and result['namedProcess']=='NNN' and result['macExecutable'],
                        'different unconverted desktop state')
        rows.append(dict(version=d['version'],simulator=d['platform'],case=k,**result))
    return rows

def verify_extension(d):
    require(d['id']==STOCK and d['binary']=='Xcode' and d['platforms']==['MacOSX'], 'extension host')
    require(d['version'] in TESTED_INSTALL_VERSIONS and len(set(d['entitlements']))==len(d['entitlements'])>0, 'missing signature metadata')
    bad=[]
    for x in d['extensions']:
        correct=x['id'].startswith(STOCK+'.')
        require(correct==x['matchesParentPrefix'] and x['platforms']==['MacOSX'], 'wrong extension metadata')
        if not correct:bad.append(x['name'])
    counts=dict(extensions=len(d['extensions']),directXPC=len(d['directXPC']),wrongExtensionPrefix=len(bad))
    require(counts==d['totals'] and 'DVTFeedbackReportingDiagnosticExtension.appex' in bad,'extension inventory')
    require(counts['extensions']==counts['wrongExtensionPrefix']==3,'review new extension prefix result')
    return dict(version=d['version'],entitlementKeys=len(d['entitlements']),**counts)

def verify_pair(d):
    a,b=d['invalid'],d['fixed']
    p,q=a['package'],b['package']
    require(p['parent']==q['parent']==PROBE and not p['child'].startswith(PROBE+'.') and q['child'].startswith(PROBE+'.'), 'prefix pair not isolated')
    require({k:v for k,v in p.items() if k!='child'}=={k:v for k,v in q.items() if k!='child'},'control inputs differ')
    require(sha(p['app']) and sha(p['extension']) and p['app']!=p['extension'], 'code digest')
    bad=verify_result(a['observation'],PROBE)
    good=verify_result(b['observation'],PROBE)
    msg=a['observation']['install']['message']
    require(bad['install']!=0 and not bad['windowCallback'] and any(s in msg for s in MISMATCH), 'negative extension control')
    require(good['install']==good['launch']==0 and good['windowCallback'], 'positive extension control')
    return dict(simulator=d['platform'],invalidInstall=bad['install'],invalidLaunch=bad['launch'],
                validInstall=good['install'],validLaunch=good['launch'],callback=good['windowCallback'],
                process=good['namedProcess'],appText=p['app'],extensionText=p['extension'])

def collect(folder,complete=True):
    installs, extensions, pairs = {},{},{}
    for item in sorted(folder.rglob('installs.json')):
        d=json.loads(item.read_bytes())
        if 'beforeLaunch' not in d.get('probe',{}):continue
        require(d['version'] not in installs, 'duplicate installation record')
        installs[d['version']]=verify_install(d)
    for item in sorted(folder.rglob('extensions-*.json')):
        d=json.loads(item.read_bytes())
        info=verify_extension(d)
        require(extensions.setdefault(d['version'],info)==info, 'conflicting metadata')
    for item in sorted(folder.rglob('prefix.json')):
        d=json.loads(item.read_bytes())
        result=verify_pair(d)
        key=item.parent.name
        require(key not in pairs,'duplicate prefix record')
        pairs[key]=dict(runner=key,**result)
    if complete:
        require(sorted(installs)==sorted(extensions)==list(VERSIONS),'incomplete Xcode version coverage')
        require(set(pairs)=={'Prefix-macos-15','Prefix-macos-26','Prefix-xcode-27'},'missing paired control')
    require(installs or pairs,'no fresh runs')
    return {'install-results':[r for v in sorted(installs) for r in installs[v]],
            'extension-inventory':[extensions[k] for k in sorted(extensions)],
            'prefix-pairs':[pairs[k] for k in sorted(pairs)]}

def export(report,destination):
    destination.mkdir(exist_ok=True,parents=True)
    for name,rows in report.items():
        if not rows:continue
        with (destination/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    print('INSTALL_EVIDENCE_VERIFIED', {k:len(v) for k,v in report.items()})

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--partial',action='store_true',help='for ongoing jobs only')
    args=parser.parse_args()
    export(collect(args.input,not args.partial),args.output)
