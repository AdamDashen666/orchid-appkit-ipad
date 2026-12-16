"""Tamper tests using *copies* of this experiment's JSON observations, without launching any programs."""
from pathlib import Path
import copy,json,sys
from verify_install import verify_install,verify_pair,verify_extension,require

def check(root):
    def first(pattern):
        return json.loads(next(iter(sorted(root.rglob(pattern)))).read_bytes())
    observed=first('installs.json')
    pair=first('prefix.json')
    inventory=first('extensions-*.json')
    for row,check_row in [(observed,verify_install),(inventory,verify_extension),(pair,verify_pair)]:
        check_row(row)
    checks=[
        (observed,verify_install,('stock','launch','status'),0),
        (observed,verify_install,('stock','launch','message'),'--stderr=<wrong>'),
        (observed,verify_install,('stock','afterLaunch','rootExecutable'),True),
        (observed,verify_install,('stock','install','message'),'unrelated failure'),
        (observed,verify_install,('probe','observations',2,'processNamed'),False),
        (observed,verify_install,('probe','windowCallback'),False),
        (observed,verify_install,('probe','observations',0,'afterSeconds'),6),
        (observed,verify_install,('desktop','windowCallback'),True),
        (observed,verify_install,('finalSHA256',),'0'*64),
        (pair,verify_pair,('fixed','package','app'),'0'*64),
        (pair,verify_pair,('invalid','package','extension'),'0'*64),
        (pair,verify_pair,('invalid','observation','install','status'),124),
        (pair,verify_pair,('fixed','observation','windowCallback'),False),
        (pair,verify_pair,('invalid','package','otherMetadata','CFBundleName'),'Changed name'),
        (pair,verify_pair,('fixed','package','child'),'org.changed.Share'),
        (inventory,verify_extension,('extensions',0,'matchesParentPrefix'),True),
        (inventory,verify_extension,('totals','wrongExtensionPrefix'),0),
        (inventory,verify_extension,('entitlements',),[])
    ]
    for source,function,path,value in checks:
        changed=copy.deepcopy(source)
        destination=changed
        for key in path[:-1]:destination=destination[key]
        require(destination[path[-1]]!=value,'change did not alter observation')
        destination[path[-1]]=value
        try:function(changed)
        except ValueError:continue
        raise AssertionError('inconsistent data accepted '+str(path))
    print('INSTALL_NEGATIVE_CONTROLS_PASS',len(checks))
if __name__=='__main__':check(Path(sys.argv[1]))
