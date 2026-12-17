"""Compare our own AppKit client, UIKit adapter, isolated board and path records.

Run against local capture directories. No Apple or simulator binary is executed.
"""
from pathlib import Path
import argparse,csv,hashlib,json,plistlib,re,struct,sys,zipfile
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from retag import commands
from windows_replay import load,rebuild,text_section
from verify_packaged_methods import method_tables
from compare_signing import snapshot

def require(value,why):
    if not value:raise ValueError(why)

def digest(b):return hashlib.sha256(b).hexdigest()
def data(file):return json.loads(file.read_bytes())
def lines(file):return file.read_text(encoding='utf8',errors='replace').splitlines()
def sdk(raw):
    version,=[struct.unpack_from('<III',raw,p+8) for c,p,n in commands(raw) if c==0x32]
    return version

def verify_client(mac,mobile,platform):
    current=sdk(mobile)
    require(sdk(mac)[0]==1 and current[:2]==(platform,17<<16),'unexpected targets')
    copy=bytearray(mac)
    pos,=[p for c,p,n in commands(copy) if c==0x32]
    struct.pack_into('<III',copy,pos+8,*current)
    require(load(rebuild(copy))==load(mobile),'inconsistent load commands')
    code=text_section(mac)
    require(len(code)>1000 and code==text_section(mobile),'main instructions changed')
    return dict(sha256=digest(mobile),sdk=current[2],text=digest(code),textBytes=len(code))

def read_pair(folder,evidence):
    ipa=folder/'OrchidInk-resign.ipa'
    snapshot(ipa)
    with zipfile.ZipFile(ipa) as z:
        prefix='Payload/MacProbe.app/'
        info=plistlib.loads(z.read(prefix+'Info.plist'))
        require(info['CFBundleIdentifier']=='org.localtest.orchidink' and info['UIDeviceFamily']==[2]
                and info['CFBundleDisplayName']=='Orchid Ink' and info['CFBundleVersion']=='1'
                and 'embedded.mobileprovision' not in {Path(k).name for k in z.namelist()},'different client')
        phone=z.read(prefix+'MacProbe')
        device_kit=z.read(prefix+'Frameworks/AppKitShim.framework/AppKitShim')
    mac=(folder/'MacProbe-mac').read_bytes()
    sim=(folder/'MacProbe-sim').read_bytes()
    sim_kit=(folder/'AppKitShim-sim').read_bytes()
    mobile=verify_client(mac,sim,7)
    device=verify_client(mac,phone,2)
    require(device['sha256']!=mobile['sha256'],'expected separate executables')
    table,extra=method_tables(device_kit,2,24000,260000)
    require((table,extra)==method_tables(sim_kit,7,24000,260000),'device and sim method tables differ')
    names={'_NSPasteboardTypeString'}|{'_OBJC_CLASS_$_'+k for k in ['NSBezierPath','NSPasteboard','NSGraphicsContext']}
    expected=names|{'_NSApplicationMain'}
    imports={m[1] for line in lines(folder/'imports.txt') if (m:=re.search(r'(\S+) \(from AppKit\)$',line))}
    require(imports==expected,'wrong imports')
    for target in ('iphoneos','iphonesimulator'):
        exported=set(lines(folder/(target+'-exports.txt')))
        require(expected<=exported and not names.intersection(lines(evidence/'Update/Editor'/(target+'-exports.txt'))),
                'incorrect set of new exports')
    with (evidence/'Active/Bindings/symbols.csv').open(encoding='utf-8-sig')as stream:
        selected={r['symbol']:int(r['files'])for r in csv.DictReader(stream)
                  if r['symbol']in names and r['sourceEditor']=='True' and r['ios_editor']==r['sim_editor']=='False'}
    require(set(selected)==names and sorted(selected.values())==[33,40,41,41],'different GUI observations')
    return table,dict(mac=digest(mac),device=device,mobile=mobile,ipa=digest(ipa.read_bytes()),
                  methods=len(table),protocolEntries=len(extra),references=selected)

def sequence(pic):
    require(pic[:8]==b'\x89PNG\r\n\x1a\n' and len(pic)>10000,'missing PNG')
    return struct.unpack_from('>II',pic,16)

def check_report(row,km,table):
    require(row['km']==km and row['schema']==1 and row['width']==800 and row['height']==336
            and row['markers']==(3 if km==42 else 4) and row['type']=='public.utf8-plain-text' and
            row['source']==f'let 公里 = {km}\n\tprint(公里)  // 山径 🏔','unexpected pasteboard round trip')
    # @(isolated && independent) boxes C's int result, while the BOOLs are booleans.
    require(type(row['isolated']) is int and row['isolated']==1 and
            all(row.get(key) is True for key in ['cleared','flipped','restored','hit','emptied','stroke']),
            'graphics or isolation assertion')
    before=[[0,0,107],[3,123,133,160,295,274,240],[1,420,153],[1,583,231],[1,800,133],[1,800,0],[1,0,0]]
    require(row['openElements']==7 and row['open']==before and
            row['elements']==row['closedElements']==9 and row['closed']==before+[[4],before[0]],
            'unexpected path trace')
    require(len(row['abi'])==28,'incomplete method set')
    for key,value in row['abi'].items():
        owner,name=key.split()
        require(owner in {'NSGraphicsContext','NSBezierPath','NSPasteboard'} and name[0] in '+-'
                and table.get(name[0]+'['+owner+' '+name[1:]+']')==value,'unmatched method '+key)

def verify(folder,evidence):
    table,summary=read_pair(folder,evidence)
    return check_session(folder,table,summary)

def verify_second(folder,first):
    # The additional run keeps the second Mac and simulator clients, not an alternate device IPA.
    mac=(folder/'MacProbe-mac').read_bytes()
    sim=(folder/'MacProbe-sim').read_bytes()
    table,extra=method_tables((folder/'AppKitShim-sim').read_bytes(),7,24000,260000)
    summary=dict(mac=digest(mac),mobile=verify_client(mac,sim,7),
                 methods=len(table),protocolEntries=len(extra),references=first['references'])
    summary=check_session(folder,table,summary)
    require(first['simulator']['platform']=='27.2' and summary['simulator']['platform']=='26.5'
            and first['simulator']['device']==summary['simulator']['device'] and
            lines(folder/'host.txt')[0]=='Xcode 26.6' and
            first['mobile']['text']!=summary['mobile']['text'],'missing separate toolchain control')
    for key in ['closed','testedMethods','changedPixels','frames','methods']:
        require(first[key]==summary[key],'different second observation '+key)
    return summary

def check_session(folder,table,summary):
    log=lines(folder/'ink.log')
    process=lines(folder/'ui.log')
    require(log.count('INK_INTERACTION_COMPLETE')==log.count('INK_DISPOSED')==1 and
        log.count('INSTALL_OWN_CONFIRMED org.localtest.orchidink 2 '+summary['mobile']['sha256'])==1,
        'incomplete simulator or installation evidence')
    target=data(folder/'selected.json')
    require(re.fullmatch(r'iPad Pro (?:11|13)-inch \(M4\)',target['device']) and
            re.fullmatch(r'\d+\.\d+',target['platform']),'not M4')
    steps=['INK_UI_PASS 42 Ink-start','INK_UI_PASS 49 Ink-advance','INK_UI_PASS 42 Ink-reset']
    require([s for s in process if s.startswith('INK_UI_PASS ')]==steps and
            data(folder/'mobile/Ink-steps.json')==[42,49,42] and
            any('TEST SUCCEEDED' in line for line in process),'incomplete touch sequence')
    shots=[(folder/(v.split()[-1]+'.png')).read_bytes() for v in steps]
    require(len(set(map(sequence,shots)))==1 and min(sequence(shots[0]))>800 and
            shots[0]!=shots[1] and shots[1]!=shots[2],'fixed or cropped screen')
    summary.update(simulator=target,captures=[digest(p) for p in shots],frames={})
    reports=[]
    buffers=[]
    for km in (42,49):
        paths=[folder/d for d in ('desktop','mobile')]
        a,b=[data(d/f'Ink-{km}.json')for d in paths]
        require(a==b,'different state or ABI')
        check_report(a,km,table)
        reports.append(a)
        raw,other=[(d/f'Ink-{km}.rgba').read_bytes()for d in paths]
        require(len(raw)==800*336*4 and raw==other,'different pixel data')
        colors=Counter(zip(raw[::4],raw[1::4],raw[2::4],raw[3::4]))
        require(colors[13,48,55,255]>20000 and colors[32,98,96,255]>20000 and
                colors[251,203,113,255]>1000 and colors[150,244,207,255]>1000,'missing shapes')
        h=digest(raw)
        require(log.count(f'INK_PIXELS {km} {h} {h} 0')==1,'pixel log mismatch')
        summary['frames'][str(km)]=h
        buffers.append(raw)
    require(reports[0]['abi']==reports[1]['abi'] and reports[0]['closed']==reports[1]['closed'],'different ABI or geometry')
    count=sum(buffers[0][i:i+4]!=buffers[1][i:i+4] for i in range(0,len(buffers[0]),4))
    require(500<count<30000,'no local pixel change or full buffer change')
    summary.update(changedPixels=count,closed=reports[0]['closed'],testedMethods=len(reports[0]['abi']))
    print('INK_COMPARE_PASS',target,'same mac and mobile pixels',2*800*336,'changed',count,
          'method types',summary['testedMethods'])
    return summary

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ['folder','evidence','destination']:p.add_argument(arg,type=Path)
    p.add_argument('--second',type=Path,help='Compare the second hosted Mac and simulator control')
    a=p.parse_args()
    s=verify(a.folder,a.evidence)
    if a.second:
        second=verify_second(a.second,s)
        require(second==data(a.second.parent/'second.json'),'changed second control')
        for sub in ['desktop','mobile']:
            for key in ['Ink-42.json','Ink-49.json','Ink-42.rgba','Ink-49.rgba']:
                require((a.folder/sub/key).read_bytes()==(a.second/sub/key).read_bytes(),
                        'toolchain comparisons differ '+key)
        print('INK_TWO_HOSTS_PASS 26.5 and 27.2')
    a.destination.write_text(json.dumps(s,indent=2,sort_keys=True)+'\n',encoding='utf8',newline='\n')
