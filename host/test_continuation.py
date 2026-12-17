"""Mutation checks for the short-lived process/stack and framework controls."""
import argparse,copy,contextlib,io
from pathlib import Path
from verify_continuation import read,policies,aborts
from verify_frameworks import validate

def exercise(root,stored):
    folder=root/'Entry'
    entry=read(folder/'entry.json')
    trials=read(folder/'policy.json')
    rejected=0
    def negative(value,check,route,change):
        nonlocal rejected
        touched=copy.deepcopy(value)
        item=touched
        for k in route[:-1]:item=item[k]
        item[route[-1]]=change
        try:
            with contextlib.redirect_stdout(io.StringIO()):check(touched)
        except ValueError:rejected+=1
        else:raise ValueError('accepted corrupted '+str(route))
    for version in ['27.1','27.3']:
        for route,change in [(['finalSHA256'],'0'*64),(['exit'],0),(['reports'],[]),(['reports',0,'pid'],99),
            (['reports',0,'frames','source'],['Xcode','IDEKit','sim/UIKitCore']),
            (['reports',0,'frames','systemFrames'],[]),(['reports',0,'origin'],'simulator'),
            (['systemLog','sim','events'],1),(['systemLog','host','assertions',0,'pid'],1)]:
            negative(entry,lambda x:aborts(folder,stored,x),['trials','Xcode-'+version]+route,change)
    for i in range(9):
        for route,change in [(['before'],'1'*64),(['spawn','steps',0,'target'],'iOS'),
            (['direct','steps',0,'simKey'],True),(['spawn','exit'],2)]:
            negative(trials,lambda x:policies(folder,entry,x),['cases',i]+route,change)
    for file in sorted((root/'Load').glob('*/read.json')):
        data=read(file)
        for i in range(len(data['observations'])):
            for route,change in [(['status'],124),(['final'],'x'),(['before','pid'],-1),(['after','mapped'],i!=0)]:
                negative(data,validate,['observations',i]+route,change)
    if rejected!=234:raise ValueError('wrong control count '+str(rejected))
    print('STOCK_NEGATIVES_PASS',rejected)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    args=p.parse_args()
    stored={read(f)['version']:read(f)['initialSHA256'] for f in (args.root/'Install').glob('*/installs.json')}
    exercise(args.root,stored)
