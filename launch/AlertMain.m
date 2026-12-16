// This is an independent minimal launcher. Its AppKit import set is checked
// against the measurements from five host IDEs. No Apple program is embedded.
#import <AppKit/AppKit.h>
#import <dlfcn.h>
int main(int argc,const char **argv) {
    @autoreleasepool {
        NSString *location=[NSBundle.mainBundle.privateFrameworksPath stringByAppendingPathComponent:@"StudioKit.framework/StudioKit"];
        if (!dlopen(location.fileSystemRepresentation,RTLD_NOW|RTLD_LOCAL)) {
            NSLog(@"ALERT_LIBRARY_MISSING %s",dlerror());
            return 2;
        }
        Class principal=NSClassFromString([NSBundle.mainBundle objectForInfoDictionaryKey:@"NSPrincipalClass"]);
        if (!principal || ![principal isSubclassOfClass:NSApplication.class]) {
            NSLog(@"ALERT_PRINCIPAL_REJECTED");
            return 3;
        }
        if (![NSAlert instancesRespondToSelector:@selector(beginSheetModalForWindow:completionHandler:)]) {
            NSLog(@"ALERT_SHEET_UNAVAILABLE");
            return 4;
        }
        NSLog(@"ALERT_LAUNCHER_PASS %@",NSStringFromClass(principal));
        return NSApplicationMain(argc,argv);
    }
}
