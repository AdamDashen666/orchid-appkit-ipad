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
Path("work/MenuHost.m").write_text(source+'\n'+Path('nib/Bridge.m').read_text(encoding="utf-8"),encoding='utf-8')
