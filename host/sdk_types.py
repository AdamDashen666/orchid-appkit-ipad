"""Compile source-level API controls without invoking the tested API or running any child in an iOS app."""
from pathlib import Path
import os,json,subprocess,re,plistlib,sys

def app_version(p):
    return plistlib.loads((p/'Contents/Info.plist').read_bytes())['CFBundleShortVersionString']
def newest():
    apps={p.resolve() for p in Path('/Applications').glob('Xcode*.app') if (p/'Contents/MacOS/Xcode').is_file()}
    return max(apps,key=lambda p:tuple(map(int,re.findall(r'\d+',app_version(p)))))
def run(env,*args,source=None):
    return subprocess.run(['xcrun',*args],capture_output=True,timeout=90,text=True,errors='replace',input=source,env=env)
def measure(app):
    swift={
        'control':'import Foundation\nlet words = "AppKit sample".split(separator: " ")',
        'window':'import AppKit\nfunc accept(_ window: NSWindow) {}',
        'service':'import ServiceManagement\nfunc accept(_ service: SMAppService) {}',
        'process':'import Foundation\nfunc accept(_ job: Process) {}',
        'connection':'import Foundation\nfunc accept(_ endpoint: NSXPCConnection) {}',
        'view':'import UIKit\nfunc accept(_ view: UIView) {}',
        'text':'import UIKit\nfunc accept(_ store: NSTextStorage) {}',
        'swiftui':'import SwiftUI\nfunc accept(_ text: Text) {}',
    }
    objc={
        'control':'#import <Foundation/Foundation.h>\nvoid consume(NSString *s){}',
        'task':'#import <Foundation/Foundation.h>\nvoid consume(NSTask *obj){}',
        'connection':'#import <Foundation/Foundation.h>\nvoid consume(NSXPCConnection *obj){}',
        'spawn':'#include <spawn.h>\nvoid consume(void){ (void)&posix_spawn; }',
        'window':'#import <AppKit/AppKit.h>\nvoid consume(NSWindow *win){}',
    }
    env=dict(os.environ,DEVELOPER_DIR=str(app/'Contents/Developer'))
    version=app_version(app)
    report={'version':version}
    for sdk,triple in [('iphoneos','arm64-apple-ios17.0'),('macosx','arm64-apple-macos14.0')]:
        result=run(env,'--sdk',sdk,'--show-sdk-path')
        if result.returncode:raise RuntimeError(result.stderr)
        path=result.stdout.strip()
        results=report[sdk]={'sdk':Path(path).name}
        for language,examples in [('swift',swift),('objc',objc)]:
            for key,source in examples.items():
                if language=='swift':
                    r=run(env,'--sdk',sdk,'swiftc','-target',triple,'-sdk',path,'-typecheck','-',source=source+'\n')
                else:
                    r=run(env,'--sdk',sdk,'clang','-target',triple,'-isysroot',path,'-fsyntax-only','-x','objective-c',
                          '-Werror=unguarded-availability','-Werror=unguarded-availability-new','-',source=source+'\n')
                errors=[s[:290] for s in r.stderr.splitlines() if 'error:' in s][:3]
                results[language+'-'+key]=dict(accepted=r.returncode==0,diagnostics=errors)
        for name in ['swift-control','objc-control']:
            if not results[name]['accepted']:raise RuntimeError(str(results[name]))
        print('TYPECHECK_RESULT',version,sdk,[(key,data["accepted"]) for key,data in results.items() if type(data)==dict],flush=True)
    Path('out',f'types-{version}.json').write_text(json.dumps(report,indent=2)+'\n')

if __name__=='__main__':
    latest=newest()
    if '--newest' in sys.argv:print(latest/'Contents/Developer')
    else:
        default=Path(subprocess.check_output(['xcode-select','-p'],text=True).strip()).resolve().parents[1]
        for app in dict.fromkeys([default,latest]):measure(app)
