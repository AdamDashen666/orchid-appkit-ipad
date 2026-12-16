#import <AppKit/AppKit.h>
#ifdef SERVICE_CONTROL
#import <ServiceManagement/ServiceManagement.h>
#endif
#import <QuartzCore/QuartzCore.h>
static void mark(NSString *event) {
    NSLog(@"MACPROBE %@", event);
    NSString *dir = NSSearchPathForDirectoriesInDomains(NSDocumentDirectory, NSUserDomainMask, YES).firstObject;
    [event writeToFile:[dir stringByAppendingPathComponent:@"probe.txt"] atomically:YES encoding:NSUTF8StringEncoding error:NULL];
}
@interface LabView : NSView
@property(strong) CATextLayer *label;
@property NSInteger taps;
@end
@implementation LabView
- (void)refresh {
    CGRect b = self.bounds;
    self.label.frame = CGRectMake(0, MAX(0, (b.size.height - 180)/2), b.size.width, 180);
    self.label.string = [NSString stringWithFormat:@"MacProbe  /  ARM64\nAppKit  →  UIKit\nTap anywhere   ·   %ld", (long)self.taps];
    CGColorRef bg = CGColorCreateSRGB(0.03, self.taps % 2 ? 0.24 : 0.09, 0.16, 1);
    self.layer.backgroundColor = bg;
    CGColorRelease(bg);
}
- (void)mouseDown:(NSEvent *)e {
    self.taps++;
    [self refresh];
    mark([NSString stringWithFormat:@"mouseDown %ld", (long)self.taps]);
}
@end
@interface LabDelegate : NSObject <NSApplicationDelegate>
@property(strong) NSWindow *window;
@property(strong) LabView *view;
@end
@implementation LabDelegate
- (void)applicationDidFinishLaunching:(NSNotification *)n {
    NSRect r = NSMakeRect(0,0,800,600);
    self.window = [[NSWindow alloc] initWithContentRect:r styleMask:NSWindowStyleMaskTitled backing:NSBackingStoreBuffered defer:NO];
    self.view = [[LabView alloc] initWithFrame:r];
    self.view.wantsLayer = YES;
    CATextLayer *t = [CATextLayer layer];
    t.fontSize = 32;
    t.contentsScale = 2;
    t.alignmentMode = kCAAlignmentCenter;
    CGColorRef c = CGColorCreateSRGB(0.36, 0.91, 0.82, 1);
    t.foregroundColor = c;
    CGColorRelease(c);
    self.view.label = t;
    [self.view.layer addSublayer:t];
    self.window.contentView = self.view;
    [self.window makeKeyAndOrderFront:nil];
    [self.view refresh];
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC), dispatch_get_main_queue(), ^{
        [self.view refresh];
        if (!self.view.taps && self.view.window && self.view.layer) mark(@"APPKIT_WINDOW_READY");
    });
}
@end
static LabDelegate *keep;
int main(int argc, const char **argv) {
    @autoreleasepool {
        #ifdef SERVICE_CONTROL
        NSLog(@"CONTROL service object %@", [SMAppService mainAppService]);
#endif
        NSApplication *app = NSApplication.sharedApplication;
        app.delegate = keep = [LabDelegate new];
        [app run];
    }
    return 0;
}

