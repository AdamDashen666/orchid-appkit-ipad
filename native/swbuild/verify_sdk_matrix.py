"""Offline cross-check for the archived 20-case diagnostic and the two four-case confirmations."""
from pathlib import Path
import argparse,json,re,csv
from collections import Counter

def require(ok,why):
    if not ok:raise ValueError(why)

def audit(root,dest=None):
    rows=[]
    for folder,version,number,os,count in [
        ('50081843466','27.3','27.3','27.2',20),('50088190410','26.6','26.5','26.5',4),('50086488705','27.3','27.3','27.2',4)]:
        p=root/folder
        data=json.loads((p/'sdk.json').read_bytes())
        result=data['results']
        confirmed=count==4
        log=(p/'sdk.log').read_text(encoding='utf8').splitlines()
        modes=['native-root','clang'] if confirmed else [
              'plain','native','native-root','native-tool','tool','clang','toolclang','both','via-driver','swiftbuild']
        require(data['host'].splitlines()[0]=='Xcode '+version and '(M4)' in data['device']['device'] and
            data['device']['platform']==os and len(result)==count and log.count('SDK_MATRIX_COMPLETE '+str(count))==1,
            'unexpected matrix or host')
        require(data['clean']==(modes if confirmed else ['native-root']),'changed method classification')
        for mode in modes:
            for tag in ('sim','device'):
                r=result[mode+'-'+tag]
                trial=tag=='sim'
                sdk=('iPhoneSimulator' if trial else 'iPhoneOS')+number+'.sdk'
                target='arm64-apple-ios18.0'+('-simulator' if trial else '')
                output=(p/(tag+'-'+mode+'.txt')).read_text(encoding='utf8')
                require(r['target']==target and r['sdk']==sdk and r['warning']==output.count('[-Wincompatible-sysroot]') and
                    log.count('SDK_BUILD '+tag+' '+mode)==1,'different tool output')
                category='built'
                if mode=='via-driver':
                    require(r['status']!=0 and 'error:' in output and not r.get('sha'),'missing driver failure')
                    category='driver failed'
                else:
                    require(r['status']==0 and re.fullmatch('[0-9a-f]{64}',r['sha']),'missing product')
                    if mode in ['plain','native-tool','tool','swiftbuild']:
                        require(r.get('rejected') and r['expectedSDK']==number and
                            r['buildVersions']==[[7 if trial else 2,18<<16,18<<16]] and
                            log.count('SDK_REJECTED '+mode+' '+tag+' '+number+' '+r['rejected'])==1,
                            'wrong rejection')
                        category='SDK 18.0 rejected'
                    else:
                        require(r['sdkVersion']==number and r['minos']=='18.0' and r['ui']=='UIKit' and
                            r['platform']==('IOSSIMULATOR' if trial else 'IOS') and
                            log.count('SDK_RESULT '+tag+' '+mode+' 0 '+str(r['warning'])+' '+r['platform'])==1,
                            'invalid target')
                        if trial:
                            require(r['answer']=='SDKSAMPLE SIMULATOR 42 UIView' and
                                    log.count('SDK_RUNTIME '+mode+' '+r['answer'])==1,'missing runtime value')
                        if confirmed:
                            require(r['warning']==0 and r['driverSDK'] is True and r['driverJobs']==1 and
                                sdk in output and '-Xclang-linker -isysroot -Xclang-linker ' in output and
                                r['deprecated']==(mode=='native-root' and version=='27.3') and
                                r['deprecated']==('--build-system native' in output and 'deprecated' in output),
                                'invalid confirmed driver')
                        if r['warning']:category='sysroot warning'
                if category.startswith(('SDK','driver')) or not trial:require('answer' not in r,'unexpected execution')
                rows.append(dict(run=folder,version=version,mode=mode,target=tag,sdk=number,category=category,
                    observedSDK=r.get('sdkVersion','18.0' if r.get('rejected') else ''),runtime=r.get('answer',''),sha=r.get('sha','')))
        if not confirmed:require('RuntimeError: review untrusted product metadata' in log,'not a negative diagnostic')
    if dest:
        with dest.open('w',encoding='utf8',newline='') as fp:
            writer=csv.DictWriter(fp,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    print('SDK_MATRIX_PASS',len(rows),dict(Counter(s['category'] for s in rows)),sum(bool(s['runtime']) for s in rows),'actual simulator runs')
    return rows

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('--csv',type=Path)
    args=p.parse_args()
    audit(args.root,args.csv)
