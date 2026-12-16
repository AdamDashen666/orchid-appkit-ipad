// An independent UIKit application. No AppKit shim, embedded compiler, analytics,
// network code, file browsing, OS changes, or reading signing credentials.
#import <UIKit/UIKit.h>
#import <TargetConditionals.h>
#import <dlfcn.h>
#import <mach-o/loader.h>
#import <mach-o/ldsyms.h>

static uint32_t platformOfSelf(void) {
    const struct mach_header_64 *header=(const struct mach_header_64 *)&_mh_execute_header;
    if (header->magic!=MH_MAGIC_64 || header->cputype!=CPU_TYPE_ARM64) return 0;
    const uint8_t *p=(const uint8_t *)(header+1);
    uint32_t left=header->sizeofcmds;
    for (uint32_t i=0;i<header->ncmds;i++) {
        if (left<8) return 0;
        const struct load_command *cmd=(const struct load_command *)p;
        if (cmd->cmdsize<8 || cmd->cmdsize>left) return 0;
        if (cmd->cmd==LC_BUILD_VERSION && cmd->cmdsize>=sizeof(struct build_version_command))
            return ((const struct build_version_command *)p)->platform;
        left-=cmd->cmdsize;p+=cmd->cmdsize;
    }
    return 0;
}
static NSString *loadOwn(NSString *leaf,int expected) {
    NSBundle *app=NSBundle.mainBundle;
    NSString *path=[app.privateFrameworksPath stringByAppendingPathComponent:[NSString stringWithFormat:@"%@.framework/%@",leaf,leaf]];
    if (![NSFileManager.defaultManager fileExistsAtPath:path]) return @"absent";
    NSString *inside=[app.bundlePath.stringByResolvingSymlinksInPath stringByAppendingString:@"/Frameworks/"];
    if (![path.stringByResolvingSymlinksInPath hasPrefix:inside]) return @"unexpected-path";
    void *lib=dlopen(path.fileSystemRepresentation,RTLD_NOW|RTLD_LOCAL);
    if (!lib) return @"load-failed";
    typedef int32_t (*Fn)(int32_t);
    Fn fn=(Fn)dlsym(lib,"orchid_witness_value");
    Dl_info info={0};
    BOOL own=fn && dladdr((void *)fn,&info) && info.dli_fname &&
        [@(info.dli_fname).stringByResolvingSymlinksInPath isEqual:path.stringByResolvingSymlinksInPath];
    NSString *result=own?(fn(6)==expected?@"pass":@"wrong-value"):@"wrong-symbol";
    dlclose(lib);
    return result;
}
static NSString *labelFor(NSString *value) {
    return @{@"pass":@"已执行",@"absent":@"文件缺失",@"unexpected-path":@"路径异常",
             @"load-failed":@"载入失败",@"wrong-symbol":@"入口不匹配",@"wrong-value":@"返回值不符"}[value]?:@"未知";
}
static NSString *describe(BOOL state) {return state?@"是":@"否";}
static NSDictionary *readFacts(void) {
    NSOperatingSystemVersion v=NSProcessInfo.processInfo.operatingSystemVersion;
    NSString *system=[NSString stringWithFormat:@"%ld.%ld.%ld",(long)v.majorVersion,(long)v.minorVersion,(long)v.patchVersion];
    NSMutableDictionary *lookup=[NSMutableDictionary dictionary];
    for (NSString *name in @[@"UIApplication",@"NSApplication",@"NSAlert",@"IDEApplication",@"NSOpenPanel",@"UIViewController"])
        lookup[name]=@((BOOL)(NSClassFromString(name)!=Nil));
    // Preflight only: do not dlopen, link against, or call desktop frameworks.
    NSDictionary *paths=@{
        @"UIKit":@"/System/Library/Frameworks/UIKit.framework/UIKit",
        @"Foundation":@"/System/Library/Frameworks/Foundation.framework/Foundation",
        @"AppKit":@"/System/Library/Frameworks/AppKit.framework/AppKit",
        @"AppKitC":@"/System/Library/Frameworks/AppKit.framework/Versions/C/AppKit",
        @"ServiceManagement":@"/System/Library/Frameworks/ServiceManagement.framework/ServiceManagement",
        @"absent":[NSBundle.mainBundle.bundlePath stringByAppendingPathComponent:@"OrchidInvalidPath.dylib"]};
    NSMutableDictionary *answers=[NSMutableDictionary dictionary];
    for (NSString *key in paths) answers[key]=@((BOOL)dlopen_preflight([paths[key] fileSystemRepresentation]));
    NSString *first=loadOwn(@"OrchidOne",42);
    NSString *second=loadOwn(@"OrchidTwo",54);
    return @{@"schema":@1,@"system":system,@"platform":@(platformOfSelf()),
        @"simulator":@((BOOL)(TARGET_OS_SIMULATOR!=0)),@"pad":@((BOOL)(UIDevice.currentDevice.userInterfaceIdiom==UIUserInterfaceIdiomPad)),
        @"classes":lookup,@"preflight":answers,@"nested":@{@"OrchidOne":first,@"OrchidTwo":second}};
}
@interface CheckViewController : UIViewController
@property(nonatomic,strong) NSDictionary *facts;
@property(nonatomic,strong) UILabel *fileState;
@property(nonatomic,strong) UIButton *counter;
@property(nonatomic) NSUInteger taps;
@end
@implementation CheckViewController
- (UILabel *)line:(NSString *)text size:(CGFloat)size bold:(BOOL)bold {
    UILabel *label=[UILabel new];
    label.text=text;label.numberOfLines=0;
    label.font=[UIFont systemFontOfSize:size weight:bold?UIFontWeightSemibold:UIFontWeightRegular];
    label.textColor=bold?UIColor.labelColor:UIColor.secondaryLabelColor;
    label.adjustsFontForContentSizeCategory=YES;
    return label;
}
- (void)save {
    NSURL *folder=[NSFileManager.defaultManager URLsForDirectory:NSDocumentDirectory inDomains:NSUserDomainMask].firstObject;
    NSURL *target=[folder URLByAppendingPathComponent:@"Orchid-check.json"];
    NSMutableDictionary *report=self.facts.mutableCopy;
    report[@"taps"]=@(self.taps);
    NSData *bytes=[NSJSONSerialization dataWithJSONObject:report options:NSJSONWritingPrettyPrinted|NSJSONWritingSortedKeys error:NULL];
    BOOL ok=bytes && [bytes writeToURL:target options:NSDataWritingAtomic error:NULL];
    self.fileState.text=ok?@"已写入「文件」› 我的 iPad › Orchid Check › Orchid-check.json":@"文稿写入失败";
    [self.counter setTitle:[NSString stringWithFormat:@"触摸测试    %lu",(unsigned long)self.taps] forState:UIControlStateNormal];
    self.counter.accessibilityValue=[NSString stringWithFormat:@"%lu",(unsigned long)self.taps];
    NSLog(@"ORCHID_CHECK_SAVE %d %lu",ok,(unsigned long)self.taps);
}
- (void)count {self.taps++;[self save];}
- (void)viewDidLoad {
    [super viewDidLoad];
    self.facts=readFacts();
    self.view.backgroundColor=UIColor.systemGroupedBackgroundColor;
    UIScrollView *scroll=[UIScrollView new];
    scroll.translatesAutoresizingMaskIntoConstraints=NO;
    [self.view addSubview:scroll];
    UIStackView *stack=[UIStackView new];
    stack.translatesAutoresizingMaskIntoConstraints=NO;
    stack.axis=UILayoutConstraintAxisVertical;
    stack.spacing=14;
    [scroll addSubview:stack];
    UILayoutGuide *safe=self.view.safeAreaLayoutGuide,*content=scroll.contentLayoutGuide;
    NSLayoutConstraint *normal=[stack.widthAnchor constraintEqualToAnchor:scroll.frameLayoutGuide.widthAnchor constant:-48];
    normal.priority=UILayoutPriorityDefaultHigh;
    [NSLayoutConstraint activateConstraints:@[
        [scroll.topAnchor constraintEqualToAnchor:safe.topAnchor],[scroll.bottomAnchor constraintEqualToAnchor:safe.bottomAnchor],
        [scroll.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor],[scroll.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor],
        [stack.topAnchor constraintEqualToAnchor:content.topAnchor constant:48],[stack.bottomAnchor constraintEqualToAnchor:content.bottomAnchor constant:-40],
        [content.widthAnchor constraintEqualToAnchor:scroll.frameLayoutGuide.widthAnchor],[stack.centerXAnchor constraintEqualToAnchor:content.centerXAnchor],
        [stack.widthAnchor constraintLessThanOrEqualToConstant:660],normal]];
    NSString *target=TARGET_OS_SIMULATOR?@"模拟器":@"设备构建";
    UILabel *brand=[self line:@"Orchid Check" size:34 bold:YES];
    brand.accessibilityIdentifier=@"brand";
    [stack addArrangedSubview:brand];
    [stack addArrangedSubview:[self line:[NSString stringWithFormat:@"%@  ·  系统 %@  ·  ARM64  ·  平台 %@",target,self.facts[@"system"],self.facts[@"platform"]] size:17 bold:NO]];
    NSDictionary *nested=self.facts[@"nested"],*names=self.facts[@"classes"],*path=self.facts[@"preflight"];
    for (NSString *key in @[@"OrchidOne",@"OrchidTwo"]) {
        UILabel *line=[self line:[NSString stringWithFormat:@"%@.framework    %@",key,labelFor(nested[key])] size:20 bold:YES];
        line.accessibilityIdentifier=key;
        line.textColor=[nested[key] isEqual:@"pass"]?UIColor.systemGreenColor:UIColor.systemOrangeColor;
        [stack addArrangedSubview:line];
    }
    [stack addArrangedSubview:[self line:@"系统库预检" size:20 bold:YES]];
    [stack addArrangedSubview:[self line:[NSString stringWithFormat:@"UIKit  %@     Foundation  %@\nAppKit  %@     ServiceManagement  %@",
        describe([path[@"UIKit"] boolValue]),describe([path[@"Foundation"] boolValue]),describe([path[@"AppKit"] boolValue]),
        describe([path[@"ServiceManagement"] boolValue])] size:17 bold:NO]];
    [stack addArrangedSubview:[self line:[NSString stringWithFormat:@"当前已注册的类\nUIApplication  %@     NSApplication  %@     IDEApplication  %@",
        describe([names[@"UIApplication"] boolValue]),describe([names[@"NSApplication"] boolValue]),describe([names[@"IDEApplication"] boolValue])] size:17 bold:NO]];
    self.counter=[UIButton buttonWithType:UIButtonTypeSystem];
    self.counter.configuration=[UIButtonConfiguration filledButtonConfiguration];
    self.counter.tintColor=UIColor.systemIndigoColor;
    self.counter.accessibilityIdentifier=@"touch";
    [self.counter.heightAnchor constraintEqualToConstant:52].active=YES;
    [self.counter addTarget:self action:@selector(count) forControlEvents:UIControlEventTouchUpInside];
    [stack addArrangedSubview:self.counter];
    self.fileState=[self line:@"" size:16 bold:NO];
    [stack addArrangedSubview:self.fileState];
    [stack addArrangedSubview:[self line:@"仅检查这个小程序与两个随包测试框架。预检结果不能证明 Xcode 可用。报告只保留在本机，不含设备标识和签名资料。" size:15 bold:NO]];
    [self save];
}
@end
@interface CheckScene : UIResponder <UIWindowSceneDelegate>
@property(nonatomic,strong) UIWindow *window;
@end
@implementation CheckScene
- (void)scene:(UIScene *)scene willConnectToSession:(UISceneSession *)session options:(UISceneConnectionOptions *)options {
    if (![scene isKindOfClass:UIWindowScene.class]) return;
    self.window=[[UIWindow alloc] initWithWindowScene:(UIWindowScene *)scene];
    self.window.rootViewController=[CheckViewController new];
    [self.window makeKeyAndVisible];
}
@end
@interface CheckApp : UIResponder <UIApplicationDelegate>
@end
@implementation CheckApp
@end
int main(int argc,char **argv) {
    @autoreleasepool {return UIApplicationMain(argc,argv,nil,NSStringFromClass(CheckApp.class));}
}
