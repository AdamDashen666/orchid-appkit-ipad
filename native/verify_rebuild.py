"""Check independent round-trip evidence for the rebuilt in-app compiler."""
from pathlib import Path
import argparse, json, re, hashlib, zipfile
import engine_inspect
from check_export import check_export
from check_ipa import require
from compare_signing import snapshot

def verify(folder,expected,engine=None,math=False):
    def text(name):return (folder/name).read_text(encoding='utf8',errors='replace')
    def records(name):return json.loads((folder/name).read_bytes())
    app=folder/'OrchidNative-resign.ipa'
    candidate=records('engine-verified.json')
    control=records('source-compiler.json')
    require(control.get('source-engine.zip')==candidate.get('source-engine.zip') and len(candidate)==2,'incomplete compiler evidence')
    source=control['source-engine.zip']
    signed=candidate[app.name]
    require(source['sha256']==expected and re.fullmatch(r'[0-9a-f]{64}',expected),'unexpected compiler input')
    run,digest=text('engine-source.txt').split()
    require(digest==expected and run.isdigit(),'inconsistent run selection')
    require(all(source[field]==signed[field] for field in ['text','textBytes','abi','dependencies','minimumOS','platform']),'compiler code or ABI changed')
    for file,meta in [(engine,source),(app,signed)]:
        if file is None:continue
        image,wrapped=engine_inspect.read(file)
        require(engine_inspect.inspect(image,packaged=wrapped)==meta,'independent compiler review mismatch')
        del image
    info=records('selected.json')
    require('(M4)' in info['device'] and info['runtimeID'].endswith(info['runtime'].replace('.','-')),'wrong runtime')
    p=text('compiler.stderr')
    steps=['CLANG_STATUS device 0','SWIFT_STATUS device 0','has platform iOS, which is different from target platform macOS',
        'CROSS_PLATFORM_NEGATIVE 1 output=0','LLD_STATUS device 0','ARM64_LINK_PASS device','CLANG_STATUS sim 0',
        'SWIFT_STATUS sim 0','LLD_STATUS sim 0','ARM64_LINK_PASS sim','ORCHID_NATIVE_RESULT Pulse-01.ipa','ARM64_BUILD_PASS']
    cursor=0
    for event in steps:
        require(p.count(event)==1 and p.find(event)>=cursor,'wrong or missing compiler event '+event)
        cursor=p.index(event)+len(event)
    pids=re.findall(r'OrchidNative\[(\d+):\d+\]',p)
    require(len(pids)>=10 and len(set(pids))==1,'expected single compiler process')
    main=text('test.log')
    for event in ['REFERENCE_CHILD_PASS','REENTRANT_MACHO_TARGET_PASS','NATIVE_CHILD_PASS','PULSE_LAUNCH_PASS']:
        require(main.count(event)==1,'missing verification '+event)
    multi=text('multi.log')
    require('Pulse' in multi and 'arm64-apple-ios17.0-simulator' in multi,'missing multiple-source example')
    for tool in ['Swift','Clang','C','LLD']:
        require(len(re.findall('^'+tool+r'\s+0\s+\d+ ms$',multi,re.M))==2,'missing stage '+tool)
    for prefix,name,observations in [('child','Orchard',['ORCHID_CHILD_VALUE laps=6 km=42','ORCHID_CHILD_READY score=42']),
            ('reference-child','Orchard',['ORCHID_CHILD_READY score=42']),('pulse-sim','Pulse',['PULSE_CHILD_READY','PULSE_RENDERED cups=3']),
            ('pulse-reference','Pulse',['PULSE_CHILD_READY','PULSE_RENDERED cups=3'])]:
        logs=text(prefix+'.log')
        require(all(s in logs for s in observations) and re.search(name+r'\[\d+:',logs),'child control mismatch '+prefix)
        require((folder/(prefix+'.png')).read_bytes().startswith(b'\x89PNG\r\n\x1a\n'),'missing simulator screenshot')
    for package in [app,folder/'Orchard-resign.ipa',folder/'Pulse-resign.ipa']:
        snapshot(package)
    for sim in [False,True]:
        check_export(folder/('Pulse-01.sim.zip' if sim else 'Pulse-01.ipa'),sim,'Pulse')
    if math:
        from arm64_math import check
        results=[]
        for key,product in [('Pulse-01.ipa','Pulse'),('Pulse-01.sim.zip','Pulse'),('Pulse-resign.ipa','Pulse'),('Orchard-resign.ipa','Orchard')]:
            case=check(folder/key,product)
            require(case['platform']==(7 if key.endswith('.zip') else 2),'wrong target')
            results.append(case)
        require(results[0]['sha256']==results[2]['sha256'],'changed Pulse arithmetic')
        print('COMPILER_EXAMPLE_CPU_CHECKS',sum(len(k['cases']) for k in results))
    print('REBUILT_NATIVE_VERIFIED',run,source['text'],info['device'],info['runtime'],'two simulator children')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('expected',help='SHA-256 of unpacked source-built library')
    p.add_argument('--engine',type=Path,help='source-engine.zip for independent binary comparison')
    p.add_argument('--math',action='store_true',help='also run the arithmetic tests with Unicorn')
    verify(**vars(p.parse_args()))
