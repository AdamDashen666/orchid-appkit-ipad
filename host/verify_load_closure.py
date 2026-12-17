"""Replay the full 27.3 strong bundle-library sweep against its pinned graph."""
from collections import Counter
from pathlib import Path, PurePosixPath
import argparse, csv, hashlib, json, re
from verify_frameworks import LIBRARIES, validate, require

VERSION='27.3'
LAUNCHER='MacOS/Xcode'
PIN='1ca0322a197e928214c13645d6ed53291d10657d502bf69826d009f945061a13'
IMAGES='9e6f1036592b731013378bc5fc03aa6cfb431e2e3b55d5377473e756ca53cf61'

def reference(root, expected=PIN):
    raw=(root/'closure-27.3.json').read_bytes()
    require(hashlib.sha256(raw).hexdigest()==expected, 'unreviewed preflight')
    pre=json.loads(raw)
    raw=(root/'loader-27.3.json').read_bytes()
    require(hashlib.sha256(raw).hexdigest()==pre['graph'], 'different graph')
    graph=json.loads(raw)
    # A repeat may have different OS build strings or diagnostics. Pin
    # every original path, architecture and byte hash independent of those.
    samples=[x for x in pre['rows'] if x['kind']=='bundle']
    identity=json.dumps(sorted((x['key'],x['hash'],x['arch']) for x in samples),
                        ensure_ascii=True,separators=(',',':')).encode()
    require(hashlib.sha256(identity).hexdigest()==IMAGES,'unreviewed startup images')
    rows={x['key']:x for x in samples}
    require(pre['version']==graph['summary']['version']==VERSION and LAUNCHER in rows and
            len(rows)==graph['summary']['images']==79 and set(rows)==set(graph['paths']), 'wrong graph')
    for key,row in rows.items():
        path=PurePosixPath(key)
        require(re.fullmatch('[a-zA-Z0-9_./+-]+',key) and str(path)==key and '..' not in path.parts and
            (key==LAUNCHER or (path.parts[0] in ['SharedFrameworks','Developer','Frameworks'] and
            ('.framework/' in key or key.endswith('.dylib')))), 'unexpected path')
        require(row['hash']==row['finalHash'] and row['arch']==graph['paths'][key]['arch'] and
                row['mobile']['name']==path.name, 'mismatched sample')
    targets={PurePosixPath(k).name:rows[k] for k in sorted(rows) if k!=LAUNCHER}
    require(len(targets)==78 and set(LIBRARIES)<=set(targets), 'duplicate or missing library')
    return pre['device'], rows[LAUNCHER]['hash'], targets

def check(folder, baseline, earlier=None, output=None):
    data=json.loads((folder/'read.json').read_bytes())
    device,launcher,targets=reference(baseline,data['reference'])
    require(data['device']==device and list(data['originals'])==[VERSION] and
            data['originals'][VERSION]['sha']==launcher,'wrong runtime, launcher or reference')
    log=(folder/'read.log').read_text(encoding='utf8').splitlines()
    rows=validate(data,log=log,libraries=list(targets))[3:]
    require(len([s for s in log if s.startswith('FRAMEWORK_OPEN ')])==81, 'unexpected requests')
    for row in rows:
        record=targets[row['image']]
        require(row['sha256']==record['hash'] and row['preflight']==record['mobile']['preflight'],
                'different preflight or binary '+row['image'])
        row['architecture']=record['arch']
        row['path']=record['key']
    if earlier:
        old=json.loads((earlier/'read.json').read_bytes())
        require(old['device']==device and old['originals'][VERSION]['sha']==launcher,'different earlier run')
        oldrows=validate(old,log=(earlier/'read.log').read_text(encoding='utf8').splitlines())
        keys=['sha256','preflight','opened','principal','result']
        def subset(items):
            return {r['image']:[r[k] for k in keys] for r in items if r['version']==VERSION and r['image'] in LIBRARIES}
        require(subset(oldrows)==subset(rows),'earlier six-library sample differs')
    if output:
        with output.open('w',newline='',encoding='utf8') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    print('CLOSURE_LOAD',len(rows),dict(Counter((x['architecture'],x['result']) for x in rows)),
          'preflight accepted then rejected',sum(x['preflight'] and not x['opened'] for x in rows))
    return rows

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('baseline',type=Path)
    p.add_argument('--earlier',type=Path)
    p.add_argument('--csv',type=Path)
    args=p.parse_args()
    check(args.folder,args.baseline,args.earlier,args.csv)
