#import "Build.h"
#import "Archive.h"
#import <TargetConditionals.h>
#import <mach-o/loader.h>
#import <mach/machine.h>
#import <sys/stat.h>
#import <dlfcn.h>
#import <unistd.h>
#import <fcntl.h>
#import <stdatomic.h>
#include <stdio.h>

typedef int32_t (*Tool)(int32_t,const char *const *);
typedef const char *(*Version)(void);
typedef struct { Tool swift,clang,link; Version version; } AvailableTools;

static BOOL tools(AvailableTools *value) {
    static dispatch_once_t once;
    static AvailableTools t;
    dispatch_once(&once,^{
        NSString *lib=[NSBundle.mainBundle.privateFrameworksPath stringByAppendingPathComponent:@"OrcCC.framework/OrcCC"];
        void *p=dlopen(lib.fileSystemRepresentation,RTLD_NOW|RTLD_LOCAL);
        if (p) {
            t.swift=(Tool)dlsym(p,"xtool_swift_frontend_run");
            t.clang=(Tool)dlsym(p,"xtool_clang_frontend_run");
            t.link=(Tool)dlsym(p,"xtool_lld_macho_run");
            t.version=(Version)dlsym(p,"xtool_compiler_engine_version");
        } else NSLog(@"OrcCC load failed %s",dlerror());
    });
    *value=t;
    return t.swift && t.clang && t.link && t.version;
}
static NSString *joinNative(NSString *folder,NSString *component){return [folder stringByAppendingPathComponent:component];}
static BOOL nativeFile(NSString *path, uint32_t kind, uint32_t platform) {
    NSData *data=[NSData dataWithContentsOfFile:path options:NSDataReadingMappedIfSafe error:nil];
    if (data.length<sizeof(struct mach_header_64)) return NO;
    const struct mach_header_64 *h=data.bytes;
    if (h->magic!=MH_MAGIC_64 || h->cputype!=CPU_TYPE_ARM64 || h->filetype!=kind ||
        h->sizeofcmds>data.length-sizeof(*h)) return NO;
    size_t off=sizeof(*h);
    for (uint32_t i=0;i<h->ncmds;i++) {
        if (off+sizeof(struct load_command)>data.length) return NO;
        const struct load_command *cmd=(const void *)((const char *)data.bytes+off);
        if (cmd->cmdsize<8 || off+cmd->cmdsize>data.length) return NO;
        if (cmd->cmd==LC_BUILD_VERSION && cmd->cmdsize>=sizeof(struct build_version_command))
            return ((const struct build_version_command *)cmd)->platform==platform;
        off+=cmd->cmdsize;
    }
    return NO;
}
static int invokeNative(Tool tool,NSArray<NSString *> *args,NSString *name,NSMutableString *log,NSString *dir) {
    const char **argv=calloc(args.count+1,sizeof(*argv));
    if (!argv) return 99;
    for (NSUInteger i=0;i<args.count;i++) argv[i]=args[i].UTF8String;
    NSString *path=joinNative(dir,@"diagnostic.txt");
    int fd=open(path.fileSystemRepresentation,O_CREAT|O_TRUNC|O_RDWR,0600);
    int saved=dup(STDERR_FILENO);
    BOOL redirect=fd>=0 && saved>=0 && dup2(fd,STDERR_FILENO)>=0;
    CFAbsoluteTime t=CFAbsoluteTimeGetCurrent();
    int status=tool((int32_t)args.count,argv);
    fflush(NULL);
    free(argv);
    if (redirect) dup2(saved,STDERR_FILENO);
    if (saved>=0) close(saved);
    if (fd>=0) close(fd);
    [log appendFormat:@"%@    %d    %.0f ms\n",name,status,1000*(CFAbsoluteTimeGetCurrent()-t)];
    if (redirect) {
        NSFileHandle *h=[NSFileHandle fileHandleForReadingAtPath:path];
        NSData *output=[h readDataOfLength:32768];
        [h closeFile];
        NSString *s=[[NSString alloc] initWithData:output encoding:NSUTF8StringEncoding];
        if (s.length) [log appendString:[s stringByReplacingOccurrencesOfString:dir.stringByDeletingLastPathComponent withString:@"."]];
    }
    return status;
}
static NSData *buildFor(AvailableTools t,BOOL sim,NSString *base,NSArray<NSString *> *paths,NSString *product,NSMutableString *log) {
    NSString *kind=sim?@"sim":@"device";
    NSString *triple=sim?@"arm64-apple-ios17.0-simulator":@"arm64-apple-ios17.0";
    NSString *dir=joinNative(base,kind);
    NSString *resources=joinNative(NSBundle.mainBundle.resourcePath,@"Native");
    if ([NSBundle.mainBundle.bundleIdentifier isEqual:@"org.localtest.orchidnative"]) resources=NSBundle.mainBundle.resourcePath;
    NSString *libs=joinNative(resources,kind);
    uint32_t platform=sim?PLATFORM_IOSSIMULATOR:PLATFORM_IOS;
    [log appendFormat:@"%@\n",triple];
    if (![NSFileManager.defaultManager createDirectoryAtPath:dir withIntermediateDirectories:NO attributes:nil error:nil]) return nil;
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
        if (invokeNative(t.swift,swift,@"Swift",log,dir) || !nativeFile(sw,MH_OBJECT,platform)) return nil;
        [objects addObject:sw];
    }
    for (NSString *path in paths) {
        if ([path.pathExtension isEqual:@"swift"]) continue;
        NSString *object=joinNative(dir,[NSString stringWithFormat:@"unit-%lu.o",(unsigned long)objects.count]);
        BOOL objc=[path.pathExtension isEqual:@"m"];
        NSArray *clang=@[@"-triple",triple,@"-emit-obj",@"-x",objc?@"objective-c":@"c",@"-fobjc-runtime=ios-17.0.0",
                         @"-ffreestanding",@"-nostdsysteminc",@"-nobuiltininc",@"-O1",@"-o",object,joinNative(base,path)];
        if (invokeNative(t.clang,clang,objc?@"Clang":@"C",log,dir) || !nativeFile(object,MH_OBJECT,platform)) return nil;
        [objects addObject:object];
    }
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
    NSData *ipa=buildFor(t,NO,cache,paths,product,log);
    if (!ipa) return nil;
#if TARGET_OS_SIMULATOR
    // The simulator test installs the *separate* simulator archive via simctl on the host.
    NSData *control=buildFor(t,YES,cache,paths,product,log);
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
