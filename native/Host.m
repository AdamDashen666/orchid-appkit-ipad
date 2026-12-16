#import <UIKit/UIKit.h>
#import <TargetConditionals.h>
#import <sys/stat.h>
#import <mach-o/loader.h>
#import <mach/machine.h>
#import "Build.h"

// Stable ABI of the pinned, linked-in XTool engine. No external processes.
typedef int32_t (*Tool)(int32_t,const char *const *);
extern int32_t xtool_swift_frontend_run(int32_t,const char *const *);
extern int32_t xtool_clang_frontend_run(int32_t,const char *const *);
extern int32_t xtool_lld_macho_run(int32_t,const char *const *);
extern const char *xtool_compiler_engine_version(void);

static int invoke(Tool tool,NSArray<NSString *> *arguments) {
    const char **argv=calloc(arguments.count+1,sizeof(*argv));
    if (!argv) return 99;
    for (NSUInteger i=0;i<arguments.count;i++) argv[i]=arguments[i].UTF8String;
    int result=tool((int32_t)arguments.count,argv);
    free(argv);
    fflush(NULL);
    return result;
}
static BOOL nativeFile(NSString *path, uint32_t kind, uint32_t platform) {
    NSData *data=[NSData dataWithContentsOfFile:path];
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
static NSString *childPath(NSString *base,NSString *component){return [base stringByAppendingPathComponent:component];}
static BOOL produce(NSString *work,BOOL sim) {
    NSString *target=sim?@"sim":@"device";
    NSString *triple=sim?@"arm64-apple-ios17.0-simulator":@"arm64-apple-ios17.0";
    uint32_t platform=sim?PLATFORM_IOSSIMULATOR:PLATFORM_IOS;
    NSString *res=NSBundle.mainBundle.resourcePath;
    NSString *src=childPath(res,@"Examples"),*libs=childPath(res,target);
    NSString *dir=childPath(work,target);
    NSString *bundle=childPath(dir,@"Payload/Orchard.app");
    NSFileManager *fm=NSFileManager.defaultManager;
    if (![fm createDirectoryAtPath:bundle withIntermediateDirectories:YES attributes:nil error:nil]) return NO;
    NSString *sw=childPath(dir,@"Score.o"),*objc=childPath(dir,@"Window.o"),*exe=childPath(bundle,@"Orchard");
    NSLog(@"NATIVE_BEGIN %@ %s",triple,xtool_compiler_engine_version());
    int clang=invoke(xtool_clang_frontend_run,@[@"-triple",triple,@"-emit-obj",@"-x",@"objective-c",
                     @"-fobjc-runtime=ios-17.0.0",@"-ffreestanding",@"-nostdsysteminc",@"-nobuiltininc",
                     @"-O1",@"-o",objc,childPath(src,@"Window.m")]);
    NSLog(@"CLANG_STATUS %@ %d",target,clang);
    NSString *modules=childPath(res,@"Modules");
    NSMutableArray *args=[@[@"-c",@"-target",triple,@"-parse-as-library",@"-module-name",@"Score",@"-o",sw,childPath(src,@"Score.swift")] mutableCopy];
    if ([fm fileExistsAtPath:modules]) {
        [args addObjectsFromArray:@[@"-O",@"-resource-dir",modules,@"-module-cache-path",childPath(dir,@"cache"),@"-no-color-diagnostics"]];
        NSLog(@"NATIVE_STANDARD_LIBRARY %@",target);
    } else [args addObject:@"-parse-stdlib"];
    int swift=invoke(xtool_swift_frontend_run,args);
    NSLog(@"SWIFT_STATUS %@ %d",target,swift);
    if (clang || swift || !nativeFile(sw,MH_OBJECT,platform) || !nativeFile(objc,MH_OBJECT,platform)) return NO;
#if TARGET_OS_SIMULATOR
    if (!sim) {
        // Prove the in-process linker rejects the incompatible macOS target
        // before checking that the next device and simulator links still work.
        NSString *wrong=childPath(dir,@"Mismatch");
        int rejected=invoke(xtool_lld_macho_run,@[@"-arch",@"arm64",@"-platform_version",@"macos",@"14.0",@"14.0",
                      @"-dylib",objc,@"-o",wrong,@"-no_adhoc_codesign"]);
        NSLog(@"CROSS_PLATFORM_NEGATIVE %d output=%d",rejected,[fm fileExistsAtPath:wrong]);
        if (rejected==0 || [fm fileExistsAtPath:wrong]) return NO;
    }
#endif
    int ld=invoke(xtool_lld_macho_run,@[@"-arch",@"arm64",@"-platform_version",sim?@"ios-simulator":@"ios",@"17.0",@"17.0",
                  @"-L",libs,objc,sw,@"-lSystem",@"-lobjc",@"-lFoundation",@"-lCoreFoundation",@"-lUIKit",
                  @"-o",exe,@"-no_adhoc_codesign"]);
    NSLog(@"LLD_STATUS %@ %d",target,ld);
    if (ld || !nativeFile(exe,MH_EXECUTE,platform)) return NO;
    if (![fm copyItemAtPath:childPath(libs,@"Child.plist") toPath:childPath(bundle,@"Info.plist") error:nil]) return NO;
    if (chmod(exe.fileSystemRepresentation,0755)!=0) return NO;
    NSLog(@"ARM64_LINK_PASS %@",target);
    return YES;
}
@interface BuildApp : UIResponder <UIApplicationDelegate>
@property(nonatomic,strong) UIWindow *window;
@property(nonatomic,strong) UILabel *label;
@end
@implementation BuildApp
- (BOOL)application:(UIApplication *)application didFinishLaunchingWithOptions:(NSDictionary *)options {
    self.window=[[UIWindow alloc] initWithFrame:UIScreen.mainScreen.bounds];
    UIViewController *vc=[UIViewController new];
    vc.view.backgroundColor=UIColor.systemBackgroundColor;
    self.window.rootViewController=vc;
    self.label=[[UILabel alloc] initWithFrame:vc.view.bounds];
    self.label.autoresizingMask=UIViewAutoresizingFlexibleWidth|UIViewAutoresizingFlexibleHeight;
    self.label.numberOfLines=0;self.label.textAlignment=NSTextAlignmentCenter;
    self.label.font=[UIFont monospacedSystemFontOfSize:20 weight:UIFontWeightMedium];
    self.label.text=@"Orchid Native\n\nSwift + Clang + LLD\nCompiling locally…";
    [vc.view addSubview:self.label];[self.window makeKeyAndVisible];
    NSThread *thread=[[NSThread alloc] initWithBlock:^{
        @autoreleasepool {
            NSString *root=NSSearchPathForDirectoriesInDomains(NSDocumentDirectory,NSUserDomainMask,YES).firstObject;
            NSString *work=childPath(root,NSUUID.UUID.UUIDString);
            BOOL ok=produce(work,NO);
#if TARGET_OS_SIMULATOR
            BOOL other=produce(work,YES);
            ok=other && ok;
#endif
            BOOL initial=ok;
            NSString *sample=childPath(NSBundle.mainBundle.resourcePath,@"Pulse");
            NSMutableDictionary *files=[NSMutableDictionary dictionary];
            for (NSString *path in @[@"Water.swift",@"Support/Canvas.swift",@"Support/Controls.m",@"Support/Progress.c"])
                files[path]=[NSString stringWithContentsOfFile:childPath(sample,path) encoding:NSUTF8StringEncoding error:nil];
            [OrchidMachBuilder buildSources:files product:@"Pulse" destination:root finished:^(NSString *file,NSString *log){
                NSString *msg=(initial && file)?@"ARM64_BUILD_PASS":@"ARM64_BUILD_FAILED";
                [log writeToFile:childPath(root,@"multi.log") atomically:YES encoding:NSUTF8StringEncoding error:nil];
                [msg writeToFile:childPath(root,@"result.txt") atomically:YES encoding:NSUTF8StringEncoding error:nil];
                NSLog(@"%@",msg);
                self.label.text=[@"Orchid Native\n\n" stringByAppendingString:msg];
            }];
        }
    }];
    thread.stackSize=32*1024*1024;
    [thread start];
    return YES;
}
@end
int main(int argc,char **argv) { @autoreleasepool {
    return UIApplicationMain(argc,argv,nil,NSStringFromClass(BuildApp.class));
} }
