#import <UIKit/UIKit.h>

// This is an independent source owner. The editor receives only URLs chosen
// in the system document browser. It cannot see this app's bundle.
@interface OriginScene:UIResponder<UIWindowSceneDelegate>
@property(nonatomic,strong) UIWindow *window;
@end
@implementation OriginScene
- (void)scene:(UIScene *)scene willConnectToSession:(UISceneSession *)session options:(UISceneConnectionOptions *)options {
    if (![scene isKindOfClass:UIWindowScene.class]) return;
    NSFileManager *fm=NSFileManager.defaultManager;
    NSURL *docs=[fm URLsForDirectory:NSDocumentDirectory inDomains:NSUserDomainMask].firstObject;
    NSURL *source=[NSBundle.mainBundle.resourceURL URLByAppendingPathComponent:@"Examples"];
    NSURL *target=[docs URLByAppendingPathComponent:@"Examples"];
    NSError *error=nil;
    BOOL ready=[fm copyItemAtURL:source toURL:target error:&error];
    UIViewController *vc=[UIViewController new];
    vc.view.backgroundColor=UIColor.systemGroupedBackgroundColor;
    UILabel *label=[UILabel new];
    label.accessibilityIdentifier=@"seed";
    label.numberOfLines=0;
    label.textAlignment=NSTextAlignmentCenter;
    label.font=[UIFont preferredFontForTextStyle:UIFontTextStyleTitle2];
    label.text=ready?@"DailyMeasure.swift\nField Notes / Orchard.xcodeproj":error.localizedDescription;
    label.translatesAutoresizingMaskIntoConstraints=NO;
    [vc.view addSubview:label];
    [NSLayoutConstraint activateConstraints:@[[label.centerXAnchor constraintEqualToAnchor:vc.view.centerXAnchor],
        [label.centerYAnchor constraintEqualToAnchor:vc.view.centerYAnchor]]];
    self.window=[[UIWindow alloc] initWithWindowScene:(UIWindowScene *)scene];
    self.window.rootViewController=vc;
    [self.window makeKeyAndVisible];
}
@end
@interface Origin:UIResponder<UIApplicationDelegate>
@end
@implementation Origin
@end
int main(int argc,char **argv) {
    @autoreleasepool {return UIApplicationMain(argc,argv,nil,NSStringFromClass(Origin.class));}
}
