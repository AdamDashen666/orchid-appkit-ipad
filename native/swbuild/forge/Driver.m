#import "OrchidDriver.h"
#import "Project.h"
#import "Tooling.h"

BOOL OrchidReadProject(NSString *root) {
    NSString *pbx=joinNative(root,@"Orchard.xcodeproj/project.pbxproj");
    NSData *bytes=[NSData dataWithContentsOfFile:pbx];
    if (!bytes || bytes.length>1048576) return NO;
    OrchidProject *p=[OrchidProject parse:bytes directory:root];
    return p.native && p.note.length==0 && [p.name isEqual:@"Orchard"] && p.paths.count==2 &&
        [p.paths containsObject:@"Score.swift"] && [p.paths containsObject:@"Window.m"];
}

static int stageFor(AvailableTools t,NSString *base,NSString *stage,BOOL sim,NSMutableString *log) {
    NSString *kind=sim?@"sim":@"device";
    NSString *triple=sim?@"arm64-apple-ios17.0-simulator":@"arm64-apple-ios17.0";
    NSString *dir=joinNative(base,kind);
    NSString *resources=joinNative(NSBundle.mainBundle.resourcePath,@"Native");
    NSString *libs=joinNative(resources,kind);
    NSString *modules=joinNative(resources,@"Modules");
    NSString *sw=joinNative(dir,@"Swift.o"),*objc=joinNative(dir,@"Window.o");
    NSString *exe=joinNative(dir,@"Application");
    uint32_t platform=sim?PLATFORM_IOSSIMULATOR:PLATFORM_IOS;
    [log appendFormat:@"%@\n",triple];
    if ([stage isEqual:@"Model"]) {
        NSArray *args=@[@"-c",@"-target",triple,@"-module-name",@"OrchidApp",@"-O",@"-resource-dir",modules,
            @"-module-cache-path",joinNative(dir,@"cache"),@"-no-color-diagnostics",@"-o",sw,
            @"-parse-as-library",joinNative(base,@"Score.swift")];
        int status=invokeNative(t.swift,args,@"Swift",log,dir);
        return status?status:nativeFile(sw,MH_OBJECT,platform)?0:91;
    }
    if ([stage isEqual:@"Views"]) {
        NSArray *args=@[@"-triple",triple,@"-emit-obj",@"-x",@"objective-c",@"-fobjc-runtime=ios-17.0.0",
            @"-ffreestanding",@"-nostdsysteminc",@"-nobuiltininc",@"-O1",@"-o",objc,joinNative(base,@"Window.m")];
        int status=invokeNative(t.clang,args,@"Clang",log,dir);
        return status?status:nativeFile(objc,MH_OBJECT,platform)?0:92;
    }
    if (![stage isEqual:@"Orchard"] || !nativeFile(sw,MH_OBJECT,platform) || !nativeFile(objc,MH_OBJECT,platform)) return 93;
    NSArray *args=@[@"-arch",@"arm64",@"-platform_version",sim?@"ios-simulator":@"ios",@"17.0",@"17.0",
        @"-L",libs,sw,objc,@"-L",joinNative(modules,sim?@"iphonesimulator":@"iphoneos"),@"-lswiftCore",
        @"-lSystem",@"-lobjc",@"-lFoundation",@"-lCoreFoundation",@"-lUIKit",@"-o",exe,@"-adhoc_codesign"];
    int status=invokeNative(t.link,args,@"LLD",log,dir);
    if (status || !nativeFile(exe,MH_EXECUTE,platform)) return status?:94;
    NSData *info=[NSData dataWithContentsOfFile:joinNative(libs,@"Child.plist")];
    if (!info) return 95;
    NSData *app=OrchidArchive([NSData dataWithContentsOfFile:exe],info,@"Orchard");
    return [app writeToFile:joinNative(dir,@"Orchard.ipa") options:NSDataWritingAtomic error:NULL]?0:96;
}

void OrchidInvokeStage(NSString *root, NSString *stage, void (^finish)(int,NSString *)) {
    if (![@[@"Model",@"Views",@"Orchard"] containsObject:stage] || !root.isAbsolutePath) {
        finish(97,@"Unsupported phase");return;
    }
    // Protect compiler state and diagnostic redirection even if the service
    // dispatches more than one task from the graph at the same time.
    static dispatch_once_t once;
    static NSLock *guard;
    dispatch_once(&once,^{guard=[NSLock new];});
    NSThread *thread=[[NSThread alloc] initWithBlock:^{
        @autoreleasepool {
            int status=98;
            NSMutableString *messages=[NSMutableString string];
            [guard lock];
            @try {
                AvailableTools t;
                if (tools(&t)) {
                    status=stageFor(t,root,stage,NO,messages);
#if TARGET_OS_SIMULATOR
                    if (status==0) status=stageFor(t,root,stage,YES,messages);
#endif
                } else [messages appendString:@"OrcCC.framework unavailable"];
            } @catch(NSException *e) {status=99; [messages appendString:@"Native compiler exception"];}
            @finally {[guard unlock];}
            finish(status,messages.copy);
        }
    }];
    thread.stackSize=32*1024*1024;
    [thread start];
}
