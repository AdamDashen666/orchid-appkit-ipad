"""Check report failures with synthetic inputs. No device, profile or certificate."""
from pathlib import Path
from verify_check import inspect, pair, load, require
from contextlib import redirect_stdout
import tempfile, json, io, copy, sys

def denied(fn,reason):
    try:fn()
    except ValueError as e:
        if reason not in str(e):raise
        return
    raise AssertionError('bad report accepted: '+reason)

def test():
    base={'schema':1,'platform':7,'simulator':True,'pad':True,'system':'26.2.0','taps':3,
          'classes':dict(UIApplication=True,UIViewController=True,NSApplication=False,IDEApplication=False,NSAlert=False,NSOpenPanel=False),
          'preflight':dict(UIKit=True,Foundation=True,AppKit=False,AppKitC=False,ServiceManagement=False,absent=False),
          'nested':dict(OrchidOne='pass',OrchidTwo='pass')}
    changes=[('platform',2,'Mach-O'),('platform',7.0,'Mach-O'),('pad',1,'environment'),('simulator',1,'environment'),
             ('pad',False,'environment'),('simulator',False,'environment'),('schema',True,'schema'),
             ('system','26.2.0\n','version'),('nested.OrchidTwo','absent','framework mismatch'),
             ('nested.OrchidOne','load-failed','framework mismatch'),('nested.OrchidTwo','forged','unknown nested'),
             ('classes.NSAlert',0,'booleans'),('classes.UIViewController',False,'UIKit controls'),
             ('preflight.absent',True,'loader control'),('preflight.UIKit',False,'loader control'),
             ('taps',1,'tap the test'),('taps',True,'counter'),('taps',-1,'counter'),
             ('classes.extra',True,'fields'),('id','private','fields')]
    with redirect_stdout(io.StringIO()):
        inspect(base,'simulator')
        denied(lambda:inspect(base),'Mach-O')
        for field,value,reason in changes:
            case=copy.deepcopy(base)
            group,key=field.split('.') if '.' in field else (None,field)
            (case if group is None else case[group])[key]=value
            denied(lambda:inspect(case,'simulator'),reason)
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'trial.json'
            f.write_text('{"schema":1,"schema":1}',encoding='utf8')
            denied(lambda:load(f),'duplicate')
            f.write_bytes(b' '*8193)
            denied(lambda:load(f),'size')
        # Synthetic parser acceptance for both types. Never create or export
        # a device-labelled file and never present a parser fixture as evidence.
        inspect(dict(base,platform=2,simulator=False))
        denied(lambda:inspect(dict(base,platform=2,simulator=False),missing=True),'simulator-only')
    print('CHECK_JSON_NEGATIVES_PASS',len(changes)+4,'synthetic only')
if __name__=='__main__':
    test()
    for item in sys.argv[1:]:pair(item)
