"""Read only the small, explicit report written by Orchid Check.
The JSON contains no attestation. Device-labelled input is never proof of the
device model, signing tool, certificate validity, installer, or Xcode support.
"""
from pathlib import Path
import argparse, json, re

def require(test,reason):
    if not test:raise ValueError(reason)

def unique(items):
    result={}
    for k,v in items:
        require(k not in result,'duplicate field')
        result[k]=v
    return result

def load(path):
    with Path(path).open('rb') as f:data=f.read(8193)
    require(0<len(data)<=8192,'unexpected report size')
    return json.loads(data.decode('utf-8-sig'),object_pairs_hook=unique)

def keys(obj,fields):
    require(type(obj)==dict and set(obj)==set(fields.split()),'unexpected or missing fields')
    return obj

def inspect(row,kind='device',missing=False):
    require(kind in ['device','simulator'],'unknown platform')
    sim=kind=='simulator'
    keys(row,'schema system platform simulator pad classes preflight nested taps')
    require(type(row['schema'])==int and row['schema']==1,'unsupported schema')
    require(type(row['platform'])==int and row['platform']==(7 if sim else 2),'wrong Mach-O platform')
    require(row['simulator'] is sim and row['pad'] is True,'not the selected iPad environment')
    require(type(row['system'])==str and re.fullmatch(r'\d{1,3}\.\d{1,3}\.\d{1,3}',row['system'],re.ASCII) and
            int(row['system'].split('.')[0])>=17,'invalid system version')
    require(type(row['taps'])==int and 0<=row['taps']<=100000,'invalid counter')
    classes=keys(row['classes'],'UIApplication NSApplication NSAlert IDEApplication NSOpenPanel UIViewController')
    checks=keys(row['preflight'],'UIKit Foundation AppKit AppKitC ServiceManagement absent')
    nested=keys(row['nested'],'OrchidOne OrchidTwo')
    require(all(type(a)==bool for a in (*classes.values(),*checks.values())),'expected booleans')
    require(all(type(v)==str and v in ('absent','unexpected-path','load-failed','wrong-value','wrong-symbol','pass')
                for v in nested.values()),'unknown nested result')
    require(not missing or sim,'the omitted fixture is simulator-only')
    print('ORCHID_CHECK_REPORT',kind,'OS',row['system'],'taps',row['taps'],'frameworks',nested)
    print('PREFLIGHT_ONLY',checks,'REGISTERED_ONLY',classes)
    require(classes['UIApplication'] and classes['UIViewController'],'UIKit controls not registered')
    require(checks['UIKit'] and checks['Foundation'] and not checks['absent'],'loader control failed')
    require(row['taps']==3 if sim else row['taps']>=3,'tap the test button three times then export the JSON')
    require(nested==dict(OrchidOne='pass',OrchidTwo='absent' if missing else 'pass'),'nested framework mismatch')
    print('ORCHID_REPORT_MATCH',kind,'omitted' if missing else 'pair','Self-report only. No signature or hardware attestation.')
    return row

def pair(path):
    root=Path(path)
    device=load(root/'selected.json')
    a=inspect(load(root/'omitted.json'),'simulator',True)
    b=inspect(load(root/'loaded.json'),'simulator')
    require({k:v for k,v in a.items() if k!='nested'}=={k:v for k,v in b.items() if k!='nested'},'control divergence')
    require('iPad Pro' in device['device'] and '(M4)' in device['device'] and
            (a['system']+'.').startswith(device['platform']+'.'),'simulator metadata mismatch')
    ui=(root/'ui.log').read_text(encoding='utf8',errors='replace')
    require('** TEST SUCCEEDED **' in ui,'test did not finish successfully')
    for tag,name in [('missing','omitted'),('pair','loaded')]:
        require('LOCAL_CHECK_INTERACTION '+tag+' 3' in ui,'missing UI evidence')
        with (root/f'Witness-{name}.png').open('rb') as f:
            require(f.read(8)==b'\x89PNG\r\n\x1a\n','missing screenshot')
    print('ORCHID_CHECK_PAIR_PASS',device['device'],device['platform'])

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path)
    p.add_argument('--pair',action='store_true',help='verify a CI output folder instead of a device report')
    args=p.parse_args()
    try:
        if args.pair:pair(args.input)
        else:inspect(load(args.input))
    except (OSError,ValueError,RecursionError,TypeError,KeyError) as error:
        raise SystemExit('Report invalid or test incomplete: '+str(error)[:160])
