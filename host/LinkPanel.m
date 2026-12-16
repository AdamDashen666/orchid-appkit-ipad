// No Objective-C messages or function calls to inspected references. Only verify
// the linker actually bound the address, then identify the image via dladdr.
#import <UIKit/UIKit.h>
#import <dlfcn.h>
extern const unsigned orchidCount;
extern const char *const orchidNames[];
extern const void *const orchidEntries[];
@interface LinkPanel : UIResponder <UIApplicationDelegate>
@end
@implementation LinkPanel
- (BOOL)application:(UIApplication *)app didFinishLaunchingWithOptions:(NSDictionary *)options {
    NSLog(@"PANEL_DID_LAUNCH");
    return YES;
}
@end
@interface LinkPanelScene : UIResponder <UIWindowSceneDelegate>
@property(nonatomic,strong) UIWindow *window;
@end
@implementation LinkPanelScene
- (void)scene:(UIScene *)scene willConnectToSession:(UISceneSession *)session options:(UISceneConnectionOptions *)options {
    if (![scene isKindOfClass:UIWindowScene.class]) return;
    NSLog(@"PANEL_SCENE_CONNECTED");
    NSMutableDictionary *images=[NSMutableDictionary dictionary];
    for (unsigned i=0;i<orchidCount;i++) {
        Dl_info info={0};
        if (!orchidEntries[i] || !dladdr(orchidEntries[i],&info) || !info.dli_fname) {
            NSLog(@"UNRESOLVED_LINK %s",orchidNames[i]); return;
        }
        images[@(orchidNames[i])]=[@(info.dli_fname) lastPathComponent];
    }
    if (images.count!=orchidCount) return;
    self.window=[[UIWindow alloc] initWithWindowScene:(UIWindowScene *)scene];
    UIViewController *vc=[UIViewController new];
    vc.view.backgroundColor=UIColor.systemBackgroundColor;
    UILabel *label=[UILabel new];
    label.textAlignment=NSTextAlignmentCenter;
    label.font=[UIFont preferredFontForTextStyle:UIFontTextStyleTitle1];
    label.numberOfLines=0;
    label.text=[NSString stringWithFormat:@"Orchid · ARM64\n%u linked names\nAddress lookup only",orchidCount];
    label.frame=vc.view.bounds;
    label.autoresizingMask=UIViewAutoresizingFlexibleWidth|UIViewAutoresizingFlexibleHeight;
    [vc.view addSubview:label];
    self.window.rootViewController=vc;
    [self.window makeKeyAndVisible];
    NSURL *folder=[NSFileManager.defaultManager URLsForDirectory:NSDocumentDirectory inDomains:NSUserDomainMask].firstObject;
    NSData *json=[NSJSONSerialization dataWithJSONObject:images options:NSJSONWritingSortedKeys error:NULL];
    if (![json writeToURL:[folder URLByAppendingPathComponent:@"providers.json"] atomically:YES]) {NSLog(@"PANEL_WRITE_FAILED"); return;}
    NSLog(@"PANEL_CLASS_LOOKUP AppKit=%d principal=%d",NSClassFromString(@"NSApplication")!=Nil,NSClassFromString(@"IDEApplication")!=Nil);
    NSLog(@"LINK_PANEL_READY %u",orchidCount);
}
@end
int main(int argc,char **argv) {
    @autoreleasepool {return UIApplicationMain(argc,argv,nil,NSStringFromClass(LinkPanel.class));}
}
