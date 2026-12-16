"""Classify Apple's known AccessibilityBundles collision without accepting conflicts with app code."""
from pathlib import Path
import sys,re
def check_runtime(text):
    system=0
    for line in text.splitlines():
        if 'implemented in both' in line:
            pair=re.findall(r'(/[^ ()]+) \(0x[a-fA-F0-9]+\)',line)
            if ('Class UIAccessibilityLoaderWebShared is implemented in both ' in line
                and len(pair)==2 and {x.split('/')[-1] for x in pair}=={'WebCore','WebKit'}
                and all('/System/Library/AccessibilityBundles/'+p.split('/')[-1]+'.axbundle/' in p and
                        '/RuntimeRoot/System/' in p and '.app/' not in p for p in pair)):
                system+=1
                print("SYSTEM_ACCESSIBILITY_WARNING",line)
                continue
            raise ValueError('duplicate Objective-C class: '+line[:350])
        if 'SHIM MISSING' in line or 'unrecognized selector' in line:
            raise ValueError('runtime error: '+line[:400])
    return system
if __name__=='__main__':
    for name in sys.argv[1:]:
        print('RUNTIME_LOG_CHECK',Path(name).name,check_runtime(Path(name).read_text(encoding="utf-8")))
