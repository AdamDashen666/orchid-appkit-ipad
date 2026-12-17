#import <UIKit/UIKit.h>

// This is an independent source owner. The editor receives only URLs chosen
// in the system document browser. It cannot see this app's bundle.
@interface OriginScene:UIResponder<UIWindowSceneDelegate,UIDocumentPickerDelegate>
@property(nonatomic,strong) UIWindow *window;
@property(nonatomic,strong) NSURL *course;
@property(nonatomic,strong) UILabel *label;
@end
@implementation OriginScene
- (void)exportExamples {
    // Copy two items using the system Save panel. Never synthesize a URL
    // outside this app and never write into another app's container.
    NSArray *urls=[NSFileManager.defaultManager contentsOfDirectoryAtURL:self.course
        includingPropertiesForKeys:nil options:NSDirectoryEnumerationSkipsHiddenFiles error:NULL];
    if (urls.count!=2) { self.label.text=@"Missing samples";return; }
    UIDocumentPickerViewController *picker=[[UIDocumentPickerViewController alloc] initForExportingURLs:urls asCopy:YES];
    picker.delegate=self;
    [self.window.rootViewController presentViewController:picker animated:YES completion:nil];
}
- (void)documentPicker:(UIDocumentPickerViewController *)controller didPickDocumentsAtURLs:(NSArray<NSURL *> *)urls {
    self.label.text=[NSString stringWithFormat:@"Saved %lu",(unsigned long)urls.count];
}
- (void)documentPickerWasCancelled:(UIDocumentPickerViewController *)controller {
    self.label.text=@"Cancelled";
}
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
    BOOL small=[NSBundle.mainBundle.bundleIdentifier hasSuffix:@".macprobe.origin"];
    label.text=ready?(small?@"Distance.swift\nField Notes / main.swift":@"DailyMeasure.swift\nField Notes / Orchard.xcodeproj"):error.localizedDescription;
    self.label=label;
    self.course=target;
    label.translatesAutoresizingMaskIntoConstraints=NO;
    [vc.view addSubview:label];
    [NSLayoutConstraint activateConstraints:@[[label.centerXAnchor constraintEqualToAnchor:vc.view.centerXAnchor],
        [label.centerYAnchor constraintEqualToAnchor:vc.view.centerYAnchor]]];
    if (ready) {
        UIButton *save=[UIButton buttonWithType:UIButtonTypeSystem];
        save.accessibilityIdentifier=@"copy-to-files";
        [save setTitle:@"Save copies to Files" forState:UIControlStateNormal];
        [save addTarget:self action:@selector(exportExamples) forControlEvents:UIControlEventTouchUpInside];
        save.translatesAutoresizingMaskIntoConstraints=NO;
        [vc.view addSubview:save];
        [NSLayoutConstraint activateConstraints:@[[save.centerXAnchor constraintEqualToAnchor:vc.view.centerXAnchor],
            [save.topAnchor constraintEqualToAnchor:label.bottomAnchor constant:22]]];
    }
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
