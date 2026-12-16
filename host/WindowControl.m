// A self-owned desktop process to separate AppKit startup from IDE dependencies.
// Emit only completed stages, and return after a short, bounded event loop.
#import <AppKit/AppKit.h>
#import <unistd.h>
static void mark(NSString *stage,BOOL visible) {
    NSDictionary *record=@{@"target":@"appkit",@"stage":stage,@"pid":@(getpid()),@"visible":@(visible),
            @"system":NSProcessInfo.processInfo.operatingSystemVersionString};
    NSData *d=[NSJSONSerialization dataWithJSONObject:record options:0 error:NULL];
    fwrite(d.bytes,1,d.length,stdout);
    fputc('\n',stdout);
    fflush(stdout);
}
int main(void) {
    @autoreleasepool {
        mark(@"main",NO);
        NSApplication *app=[NSApplication sharedApplication];
        mark(@"application",NO);
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        [app finishLaunching];
        mark(@"launched",NO);
        NSWindow *w=[[NSWindow alloc] initWithContentRect:NSMakeRect(90,90,480,300)
            styleMask:NSWindowStyleMaskTitled backing:NSBackingStoreBuffered defer:NO];
        w.title=@"Orchid window control";
        [w makeKeyAndOrderFront:nil];
        [w display];
        mark(@"displayed",w.visible);
        [[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:3.0]];
        mark(@"finished",w.visible);
        [w orderOut:nil];
    }
    return 0;
}
