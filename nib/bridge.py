"""Generate a separate build of the lab's Mac shim. It never changes upstream."""
from pathlib import Path
source=Path("work/Host.m").read_text(encoding='utf-8')
key='__attribute__((visibility("default"))) int NSApplicationMain'
old='delegate = [NSClassFromString(delegateName) new];'
assert source.count(key)==1 and source.count(old)==1
source=source.replace(key,'static id readStudioMenu(NSString *name);\n'+key)
source=source.replace(old,'''delegate = readStudioMenu(info[@"NSMainNibFile"]);
    if (!delegate) { NSLog(@"MENU_NOT_CONNECTED");return 5; }
    delegateName = NSStringFromClass([delegate class]);''')
import os
bridge=Path('nib/Bridge.m').read_text(encoding="utf-8")
if os.getenv('ORCHID_RUNTIME_NIB')=='1':
    source+='\n'+Path('nib/RuntimeMenu.h').read_text()+'\n'+Path('nib/RuntimeBridge.m').read_text()
    start=bridge.index('    NSString *file=')
    end=bridge.index('    if (![record',start)
    bridge=bridge[:start]+'    NSDictionary *record=runtimeMenu(nib);\n'+bridge[end:]
    assert 'dictionaryWithContentsOfFile' not in bridge and 'ofType:@"plist"' not in bridge
Path("work/MenuHost.m").write_text(source+'\n'+bridge,encoding='utf-8')
