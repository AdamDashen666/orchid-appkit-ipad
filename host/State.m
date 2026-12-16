// Measure whether CoreGraphics can see a known window in this runner session.
// Limit the startup sheet description to this disposable runner's stock Xcode.
#import <AppKit/AppKit.h>
#import <ApplicationServices/ApplicationServices.h>
#import <CoreGraphics/CoreGraphics.h>
#include <unistd.h>
#import "Panel.h"
static NSArray *observe(pid_t pid) {
    NSArray *windows=CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionAll,kCGNullWindowID));
    NSMutableArray *records=[NSMutableArray array];
    for (NSDictionary *item in windows) {
        if ([item[(id)kCGWindowOwnerPID] intValue]!=pid) continue;
        NSDictionary *bounds=item[(id)kCGWindowBounds];
        NSString *title=item[(id)kCGWindowName];
        int w=[bounds[@"Width"] intValue],h=[bounds[@"Height"] intValue];
        if (w<60 || h<60) continue;
        NSString *panel=nil;
        if ([item[(id)kCGWindowLayer] integerValue]==8 && [NSProcessInfo.processInfo.environment[@"GITHUB_ACTIONS"] isEqual:@"true"] &&
            [[NSRunningApplication runningApplicationWithProcessIdentifier:pid].bundleIdentifier isEqual:@"com.apple.dt.Xcode"] &&
            title.length<100 && [title rangeOfCharacterFromSet:[NSCharacterSet characterSetWithCharactersInString:@"/\\@"]].location==NSNotFound)
            panel=title;
        [records addObject:@{@"displayed":@([item[(id)kCGWindowIsOnscreen] boolValue]),
          @"panelTitle":panel?:@"",
          @"layer":item[(id)kCGWindowLayer]?:@0,@"sized":@(w>200&&h>100),@"width":@(w),@"height":@(h),
          @"named":@(title.length>0),@"sampleTitle":@([title containsString:@"TrailStats"]||[title containsString:@"main.swift"])}];
    }
    return records;
}
int main(int argc,char **argv) { @autoreleasepool {
    if (argc!=2) return 2;
    pid_t pid=atoi(argv[1]);
    NSWindow *window=nil;
    if (!pid) {
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
        [NSApp finishLaunching];
        window=[[NSWindow alloc] initWithContentRect:NSMakeRect(50,90,488,319)
                        styleMask:NSWindowStyleMaskTitled|NSWindowStyleMaskClosable
                        backing:NSBackingStoreBuffered defer:NO];
        window.title=@"TrailStats";
        [window makeKeyAndOrderFront:nil];
        [window display];
        [[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:.75]];
        pid=getpid();
    }
    NSRunningApplication *app=[NSRunningApplication runningApplicationWithProcessIdentifier:pid];
    BOOL ax=AXIsProcessTrusted();
    NSDictionary *controls=window?@{}:classifyPanel(pid);
    NSDictionary *object=@{@"active":@(app.active),@"started":@(app.finishedLaunching),@"hidden":@(app.hidden),@"ax":@(ax),@"panel":controls,
        @"policy":@(app.activationPolicy),@"control":@(window!=nil),@"windowList":observe(pid)};
    NSData *data=[NSJSONSerialization dataWithJSONObject:object options:0 error:nil];
    fwrite(data.bytes,1,data.length,stdout);
    [window orderOut:nil];
    return 0;
}}
