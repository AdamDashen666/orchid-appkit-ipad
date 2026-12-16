#import <AppKit/AppKit.h>
#import <unistd.h>
static void record(NSString *phase,BOOL visible) {
    NSBundle *bundle=NSBundle.mainBundle;
    NSDictionary *items=bundle.infoDictionary;
    NSDictionary *row=@{@"stage":phase,@"pid":@(getpid()),@"visible":@(visible),
        @"target":@"Mac",@"system":NSProcessInfo.processInfo.operatingSystemVersionString,
        @"simKey":@((BOOL)(getenv("SIMULATOR_UDID")!=NULL)),
        @"app":@([bundle.bundlePath.pathExtension isEqual:@"app"]),
        @"package":@([items[@"CFBundlePackageType"] isEqual:@"APPL"]),
        @"identifier":@((BOOL)(bundle.bundleIdentifier.length>0)),
        @"principal":@([items[@"NSPrincipalClass"] isEqual:@"NSApplication"])};
    NSData *data=[NSJSONSerialization dataWithJSONObject:row options:0 error:NULL];
    fwrite(data.bytes,1,data.length,stdout);
    fputc('\n',stdout);
    fflush(stdout);
}
int main(void) {
    @autoreleasepool {
        record(@"main",NO);
        NSApplication *app=NSApplication.sharedApplication;
        record(@"shared",NO);
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        [app finishLaunching];
        record(@"launched",NO);
        NSWindow *w=[[NSWindow alloc] initWithContentRect:NSMakeRect(100,100,420,280) styleMask:NSWindowStyleMaskTitled
               backing:NSBackingStoreBuffered defer:NO];
        w.title=@"Orchid package control";
        [w makeKeyAndOrderFront:nil];
        [w display];
        record(@"visible",w.visible);
        [NSRunLoop.currentRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:1.0]];
        record(@"finished",w.visible);
        [w orderOut:nil];
    }
    return 0;
}
