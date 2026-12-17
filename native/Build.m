#import "Tooling.h"
static NSData *buildFor(AvailableTools t,BOOL sim,NSString *base,NSArray<NSString *> *paths,NSString *product,NSMutableString *log,NSString *phase) {
    NSString *kind=sim?@"sim":@"device";
    NSString *triple=sim?@"arm64-apple-ios17.0-simulator":@"arm64-apple-ios17.0";
    NSString *dir=joinNative(base,kind);
    NSString *resources=joinNative(NSBundle.mainBundle.resourcePath,@"Native");
    if ([NSBundle.mainBundle.bundleIdentifier isEqual:@"org.localtest.orchidnative"]) resources=NSBundle.mainBundle.resourcePath;
    NSString *libs=joinNative(resources,kind);
    uint32_t platform=sim?PLATFORM_IOSSIMULATOR:PLATFORM_IOS;
    [log appendFormat:@"%@\n",triple];
    if (![NSFileManager.defaultManager createDirectoryAtPath:dir withIntermediateDirectories:YES attributes:nil error:nil]) return nil;
    NSString *sw=joinNative(dir,@"Swift.o"),*exe=joinNative(dir,@"Application");
    NSString *moduleRoot=joinNative(resources,@"Modules");
    NSMutableArray *inputs=[NSMutableArray new],*objects=[NSMutableArray new];
    BOOL hasMain=NO;
    for (NSString *path in paths) if ([path.pathExtension isEqual:@"swift"]) {
        [inputs addObject:joinNative(base,path)];
        if ([path.lastPathComponent isEqual:@"main.swift"]) hasMain=YES;
    }
    if (inputs.count) {
        NSMutableArray *swift=[@[@"-c",@"-target",triple,@"-module-name",@"OrchidApp",
            @"-O",@"-resource-dir",moduleRoot,@"-module-cache-path",joinNative(dir,@"cache"),@"-no-color-diagnostics",@"-o",sw] mutableCopy];
        if (!hasMain) [swift addObject:@"-parse-as-library"];
        [swift addObjectsFromArray:inputs];
        if ((!phase || [phase isEqual:@"Swift"]) && invokeNative(t.swift,swift,@"Swift",log,dir)) return nil;
        if (!nativeFile(sw,MH_OBJECT,platform)) return nil;
        [objects addObject:sw];
    }
    if ([phase isEqual:@"Swift"]) return NSData.data;
    for (NSString *path in paths) {
        if ([path.pathExtension isEqual:@"swift"]) continue;
        NSString *object=joinNative(dir,[NSString stringWithFormat:@"unit-%lu.o",(unsigned long)objects.count]);
        BOOL objc=[path.pathExtension isEqual:@"m"];
        NSArray *clang=@[@"-triple",triple,@"-emit-obj",@"-x",objc?@"objective-c":@"c",@"-fobjc-runtime=ios-17.0.0",
                         @"-ffreestanding",@"-nostdsysteminc",@"-nobuiltininc",@"-O1",@"-o",object,joinNative(base,path)];
        if ((!phase || [phase isEqual:@"Clang"]) && invokeNative(t.clang,clang,objc?@"Clang":@"C",log,dir)) return nil;
        if (!nativeFile(object,MH_OBJECT,platform)) return nil;
        [objects addObject:object];
    }
    if ([phase isEqual:@"Clang"]) return NSData.data;
    if (phase && ![phase isEqual:@"Link"]) return nil;
    NSMutableArray *ld=[@[@"-arch",@"arm64",@"-platform_version",sim?@"ios-simulator":@"ios",@"17.0",@"17.0",@"-L",libs] mutableCopy];
    [ld addObjectsFromArray:objects];
    if (inputs.count) {
        [ld addObjectsFromArray:@[@"-L",joinNative(moduleRoot,sim?@"iphonesimulator":@"iphoneos"),@"-lswiftCore"]];
    }
    [ld addObjectsFromArray:@[@"-lSystem",@"-lobjc",@"-lFoundation",@"-lCoreFoundation",@"-lUIKit",@"-o",exe,@"-adhoc_codesign"]];
    if (invokeNative(t.link,ld,@"LLD",log,dir) || !nativeFile(exe,MH_EXECUTE,platform)) return nil;
    NSMutableDictionary *info=[NSMutableDictionary dictionaryWithContentsOfFile:joinNative(libs,@"Child.plist")];
    info[@"CFBundleName"]=info[@"CFBundleDisplayName"]=info[@"CFBundleExecutable"]=product;
    if (![product isEqual:@"Orchard"]) info[@"CFBundleIdentifier"]=[@"org.localtest.orchidchild." stringByAppendingString:product.lowercaseString];
    NSData *metadata=[NSPropertyListSerialization dataWithPropertyList:info format:NSPropertyListXMLFormat_v1_0 options:0 error:nil];
    return OrchidArchive([NSData dataWithContentsOfFile:exe],metadata,product);
}
#ifdef ORCHID_STUDIO
@protocol OrchidPlanning
+ (void)runProduct:(NSString *)product paths:(NSArray<NSString *> *)paths root:(NSString *)root
           perform:(int32_t (^)(NSString *))perform completion:(void (^)(BOOL,NSString *))completion;
@end

static Class<OrchidPlanning> serviceClass(void) {
    static dispatch_once_t once;
    static Class<OrchidPlanning> planner;
    dispatch_once(&once,^{
        NSString *dylib=joinNative(NSBundle.mainBundle.privateFrameworksPath,@"OrchidPlan.framework/OrchidPlan");
        if (dlopen(dylib.fileSystemRepresentation,RTLD_LOCAL|RTLD_NOW)) {
            Class service=NSClassFromString(@"OrchidPlanService");
            if ([service respondsToSelector:@selector(runProduct:paths:root:perform:completion:)]) planner=service;
        }
    });
    return planner;
}
#import "ComponentCheck.h"

static BOOL plannedBuild(AvailableTools tools,NSString *base,NSArray<NSString *> *paths,NSString *product,NSMutableString *log) {
    Class<OrchidPlanning> planner=serviceClass();
    if (!planner) {
        [log appendString:@"未能载入 Swift Build，请检查 OrchidPlan.framework 的签名。\n"];
        return NO;
    }
    // This is the dedicated compiler thread. The main thread stays available.
    dispatch_semaphore_t settled=dispatch_semaphore_create(0);
    NSLock *mutex=[NSLock new];
    __block BOOL complete=NO;
    __block NSString *trace=nil;
    [planner runProduct:product paths:paths root:base perform:^int32_t(NSString *phase){
        @autoreleasepool {
            if (![@[@"Swift",@"Clang",@"Link"] containsObject:phase]) return 96;
            [mutex lock];
            @try {
                [log appendFormat:@"\nSwift Build · %@\n",phase];
                for (int i=0;i<1+TARGET_OS_SIMULATOR;i++) {
                    NSData *value=buildFor(tools,i!=0,base,paths,product,log,phase);
                    if (!value) return 1;
                    if ([phase isEqual:@"Link"]) {
                        NSString *file=joinNative(base,i?@"sim/Result.ipa":@"device/Result.ipa");
                        if (![value writeToFile:file options:NSDataWritingWithoutOverwriting error:NULL]) return 97;
                    }
                }
                return 0;
            } @catch(NSException *ex) {
                [log appendString:@"本地编译阶段发生异常\n"];
                return 98;
            } @finally {[mutex unlock];}
        }
    } completion:^(BOOL passed,NSString *events){
        complete=passed;
        trace=events.copy;
        dispatch_semaphore_signal(settled);
    }];
    dispatch_semaphore_wait(settled,DISPATCH_TIME_FOREVER);
    [log appendFormat:@"\nSwift Build · %@\n",complete?@"构建完成":@"已停止"];
    if (!complete) [log appendFormat:@"%@\n",trace?:@""];
#if TARGET_OS_SIMULATOR
    // Retain only phase metadata for the disposable simulator. No source text.
    NSString *folder=[NSSearchPathForDirectoriesInDomains(NSCachesDirectory,NSUserDomainMask,YES) firstObject];
    NSMutableArray *events=[NSMutableArray array];
    for (NSString *line in [trace componentsSeparatedByString:@"\n"])
        if ([line hasPrefix:@"STUDIO_"] || ([line hasPrefix:@"SWB_"] && ![line hasPrefix:@"SWB_ERROR "])) [events addObject:line];
    NSDictionary *record=@{@"product":product,@"paths":paths,@"completed":@(complete),@"events":events,
        @"pid":@(getpid()),@"time":@(NSProcessInfo.processInfo.systemUptime)};
    NSData *bytes=[NSJSONSerialization dataWithJSONObject:record options:NSJSONWritingSortedKeys error:NULL];
    [bytes writeToFile:joinNative(folder,[NSString stringWithFormat:@"Studio-%@.json",base.lastPathComponent])
            options:NSDataWritingWithoutOverwriting error:NULL];
#endif
    return complete;
}
#endif
static NSString *exportBuild(NSDictionary *sources,NSString *product,NSString *folder,NSString *cache,NSMutableString *log) {
    AvailableTools t;
    if (!tools(&t)) { [log appendString:@"无法装载 OrcCC.framework，请检查内嵌框架签名。"];return nil; }
    [log appendFormat:@"%s\n",t.version()];
    NSFileManager *fm=NSFileManager.defaultManager;
    NSError *error=nil;
    NSArray *paths=[sources.allKeys sortedArrayUsingSelector:@selector(compare:)];
    [log appendFormat:@"%@ · %lu 个源文件\n",product,(unsigned long)paths.count];
    if (![fm createDirectoryAtPath:cache withIntermediateDirectories:NO attributes:nil error:&error]) {
        [log appendString:error.localizedDescription];return nil;
    }
    for (NSString *name in paths) {
        NSString *dest=joinNative(cache,name);
        if (![fm createDirectoryAtPath:dest.stringByDeletingLastPathComponent withIntermediateDirectories:YES attributes:nil error:&error] ||
            ![[sources[name] dataUsingEncoding:NSUTF8StringEncoding] writeToFile:dest options:NSDataWritingWithoutOverwriting error:&error]) {
            [log appendString:error.localizedDescription ?: @"无法写入源文件"];return nil;
        }
    }
#ifdef ORCHID_STUDIO
    if (!plannedBuild(t,cache,paths,product,log)) return nil;
    NSData *ipa=[NSData dataWithContentsOfFile:joinNative(cache,@"device/Result.ipa")];
#else
    NSData *ipa=buildFor(t,NO,cache,paths,product,log,nil);
#endif
    if (!ipa) return nil;
#if TARGET_OS_SIMULATOR
    // The simulator test installs the *separate* simulator archive via simctl on the host.
#ifdef ORCHID_STUDIO
    NSData *control=[NSData dataWithContentsOfFile:joinNative(cache,@"sim/Result.ipa")];
#else
    NSData *control=buildFor(t,YES,cache,paths,product,log,nil);
#endif
    if (!control) return nil;
#endif
    for (NSInteger i=1;i<=999;i++) {
        NSString *name=[NSString stringWithFormat:@"%@-%02ld.ipa",product,(long)i];
        NSString *path=joinNative(folder,name);
        if ([fm fileExistsAtPath:path]) continue;
#if TARGET_OS_SIMULATOR
        NSString *simName=[name.stringByDeletingPathExtension stringByAppendingString:@".sim.zip"];
        if (![control writeToFile:joinNative(folder,simName) options:NSDataWritingWithoutOverwriting error:&error]) {
            [log appendString:error.localizedDescription ?: @"模拟器对照写入失败"];return nil;
        }
#endif
        if (![ipa writeToFile:path options:NSDataWritingWithoutOverwriting error:&error]) {
            [log appendString:error.localizedDescription ?: @"导出失败"];return nil;
        }
        return name;
    }
    [log appendString:@"导出目录已满"];return nil;
}
static atomic_bool working;
@implementation OrchidMachBuilder
+ (void)buildSources:(NSDictionary<NSString *,NSString *> *)sources product:(NSString *)product destination:(NSString *)folder
         finished:(void (^)(NSString *,NSString *))finish {
    if (!product.length || [product rangeOfString:@"^[A-Za-z][A-Za-z0-9]{0,39}$" options:NSRegularExpressionSearch].length!=product.length ||
        !sources.count || sources.count>12) { finish(nil,@"请检查目标名与文件清单");return; }
    NSUInteger total=0;
    for (NSString *name in sources) {
        total+=[sources[name] lengthOfBytesUsingEncoding:NSUTF8StringEncoding];
        if (total>131072 || !sources[name].length || [name hasPrefix:@"~"] || name.isAbsolutePath ||
            [name containsString:@"\\"] || ![@[@"swift",@"m",@"c"] containsObject:name.pathExtension]) {
            finish(nil,@"请检查路径和内容，最多 128 KiB");return;
        }
        for (NSString *part in name.pathComponents) if ([part hasPrefix:@"."]) {finish(nil,@"无效源文件路径");return;}
    }
    if (atomic_exchange(&working,true)) { finish(nil,@"已有原生构建正在进行");return; }
    NSThread *thread=[[NSThread alloc] initWithBlock:^{
        @autoreleasepool {
            NSMutableString *log=[NSMutableString string];
            NSString *cache=joinNative(NSTemporaryDirectory(),NSUUID.UUID.UUIDString);
            NSString *file=nil;
            @try { file=exportBuild(sources,product,folder,cache,log); }
            @catch(NSException *exc) { [log appendString:exc.reason ?: @"构建发生异常"]; }
            @finally {
                [NSFileManager.defaultManager removeItemAtPath:cache error:nil];
                atomic_store(&working,false);
            }
            NSLog(@"ORCHID_NATIVE_RESULT %@ %@",file,log);
            dispatch_async(dispatch_get_main_queue(),^{ finish(file,log.copy); });
        }
    }];
    thread.stackSize=32*1024*1024;
    [thread start];
}
@end
