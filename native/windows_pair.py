"""Validate outputs built by Windows before running only the simulator controls on macOS."""
from pathlib import Path
import json,hashlib,sys,zipfile,os
from check_export import check_export,require,text_section
from compare_signing import snapshot,compare
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check(root,host=None,emulate=False,original=None,identical=False,read_only=False):
    keys=['OrchardC','OrchardSwift','PulseSwift','Updated']
    observations=[]
    device={}
    for sub in ('device','sim'):
        sim=sub=='sim'
        folder=root/sub
        data=json.loads((folder/'build.json').read_bytes())
        require([d['case'] for d in data]==keys,'wrong output set')
        for row in data:
            name=row['case']
            product='Pulse' if name=='PulseSwift' else 'Orchard'
            require(row['target']=='arm64-apple-ios17.0'+('-simulator' if sim else ''),'wrong platform')
            require(row['product']==product,'wrong app')
            raw=folder/(name+('.sim.zip' if sim else '-lld.ipa'))
            require(digest(raw)==row['raw'] and check_export(raw,sim,product)==row['text'],'changed file')
            if not sim:
                sealed=folder/(name+'-resign.ipa')
                require(digest(sealed)==row['archive'],'changed ad hoc file')
                compare(snapshot(raw,editor_export=True),snapshot(sealed))
                device[name]=row
            else:
                require(row['inputs']==device[name]['inputs'],'simulator build inputs differ')
            if original:
                baseline=json.loads((original/sub/'build.json').read_bytes())
                local,=[item for item in baseline if item['case']==name]
                require(row['inputs']==local['inputs'],'independent build has different input sources')
                print('WINDOWS_COMPARISON',sub,name,'textEqual',row['text']==local['text'],'archiveEqual',row['raw']==local['raw'])
                if identical:
                    require(row==local and digest(original/sub/raw.name)==digest(raw),'raw archive or metadata differs')
                    if not sim:require(digest(original/sub/sealed.name)==digest(sealed),'bundle signing changed between builds')
            if emulate:
                import arm64_math as arm
                for pkg in ([raw] if sim else [raw,sealed]):
                    result=arm.check(pkg,product,name=='Updated')
                    require(result['platform']==(7 if sim else 2),'wrong target for math')
                    result.update(case=name)
                    observations.append(result)
    if emulate:
        for name in keys:
            rows=[item for item in observations if item['case']==name]
            require(len(rows)==3 and all(t['cases']==rows[0]['cases'] for t in rows),'arithmetic differs by target')
        if read_only:
            require(json.loads((root/'arm64-math.json').read_bytes())==observations,'arithmetic record mismatch')
        else:
            (root/'arm64-math.json').write_text(json.dumps(observations,indent=2)+'\n',encoding='utf-8')
        print('WINDOWS_LEAF_PASS',sum(len(row['cases']) for row in observations),'pure arithmetic cases')
    if host:
        checks={'OrchardC':'ORCHARD_INTERACTION_PASS org.localtest.orchidchild 42 49 42 35 42',
                'OrchardSwift':'ORCHARD_INTERACTION_PASS org.localtest.orchidchild 42 49 42 35 42',
                'PulseSwift':'PULSE_INTERACTION_PASS org.localtest.orchidchild.pulse 750 1000 0 0 250',
                'Updated':'ORCHARD_EDIT_PASS 45 52 45'}
        for case,marker in checks.items():
            result=(host/(case+'.log')).read_text(encoding='utf-8')
            require(marker in result and 'Executed 1 test, with 0 failures' in result and 'SUCCEEDED **' in result,'UI control failed for '+case)
            product='Pulse' if case=='PulseSwift' else 'Orchard'
            with zipfile.ZipFile(root/'sim'/(case+'.sim.zip')) as z:
                before=z.read(f'Payload/{product}.app/{product}')
                after=(host/(case+'.sim.bin')).read_bytes()
                require(text_section(before)==text_section(after),'text changed during macOS signing')
            print('WINDOWS_TO_MAC_SIM_PASS',case,marker)
        for case,row in device.items():
            log=(host/(case+'.sign.log')).read_text(encoding='utf-8')
            require(('DEVICE_STRICT_PASS '+row['archive']) in log,'missing Apple signature check '+case)
        print('WINDOWS_ADHOC_CODESIGN_PASS',len(keys))
    print('WINDOWS_BUILD_PAIR_PASS',len(keys),'apps x 2 platforms')
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--mac',type=Path)
    p.add_argument('--emulate',action='store_true')
    p.add_argument('--original',type=Path)
    p.add_argument('--identical',action='store_true')
    a=p.parse_args()
    if a.identical and not a.original:p.error('--identical needs --original')
    check(a.root,a.mac,a.emulate,a.original,a.identical)
