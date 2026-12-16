#import <AppKit/AppKit.h>
@interface LocalStudioApplication : NSApplication
@end
@implementation LocalStudioApplication
- (instancetype)init {
    if ((self=[super init])) NSLog(@"LAB_ENTRY selected principal %@",NSStringFromClass(self.class));
    return self;
}
@end
@interface LocalStudioDelegate : NSObject <NSApplicationDelegate>
@property(strong) NSWindow *window;
@end
@implementation LocalStudioDelegate
- (void)applicationDidFinishLaunching:(NSNotification *)event {
    if (![NSApp isKindOfClass:LocalStudioApplication.class]) {NSLog(@"LAB_ENTRY wrong principal");return;}
    NSRect frame=NSMakeRect(0,0,640,520);
    self.window=[[NSWindow alloc] initWithContentRect:frame styleMask:NSWindowStyleMaskTitled backing:NSBackingStoreBuffered defer:NO];
    NSView *root=[[NSView alloc] initWithFrame:frame];
    NSTextField *label=[NSTextField labelWithString:@"Orchid   /   StudioKit.framework"];
    label.identifier=@"brand";
    label.frame=NSMakeRect(36,54,600,54);
    [root addSubview:label];
    NSTextField *detail=[NSTextField labelWithString:@"NSApplicationMain  →  LocalStudioApplication  →  LocalStudioDelegate"];
    detail.identifier=@"file";
    detail.frame=NSMakeRect(36,112,670,46);
    [root addSubview:detail];
    self.window.contentView=root;
    [self.window makeKeyAndOrderFront:nil];
    NSLog(@"LAB_ENTRY WINDOW_READY");
}
@end
