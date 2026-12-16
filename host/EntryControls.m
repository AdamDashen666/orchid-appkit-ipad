#import <AppKit/AppKit.h>
#import <dlfcn.h>
#import <unistd.h>

// The same Mac instruction stream is used for the loose executable and every
// bundle. Only the surrounding resources and Info.plist identify each test.
static void mark(NSString *stage,BOOL state) {
    NSDictionary *info=@{@"stage":stage,@"ok":@(state),@"pid":@(getpid()),
        @"system":NSProcessInfo.processInfo.operatingSystemVersionString,
        @"simKey":@((BOOL)(getenv("SIMULATOR_UDID")!=NULL)),@"target":@"launcher"};
    NSData *data=[NSJSONSerialization dataWithJSONObject:info options:0 error:NULL];
    fwrite(data.bytes,1,data.length,stdout);
    fputc('\n',stdout);
    fflush(stdout);
}
@interface StudioMenuDelegate:NSObject <NSApplicationDelegate>
@property(strong) IBOutlet NSMenu *fileCommands;
@property(nonatomic) NSUInteger count;
@end
@implementation StudioMenuDelegate
- (IBAction)openSample:(id)sender {self.count++;}
- (IBAction)countLines:(id)sender {self.count+=2;}
- (void)applicationDidFinishLaunching:(NSNotification *)event {
    BOOL matches=self.fileCommands.numberOfItems==2 && [self.fileCommands itemAtIndex:0].target==self;
    if (matches) {
        [self.fileCommands performActionForItemAtIndex:0];
        [self.fileCommands performActionForItemAtIndex:1];
    }
    mark(@"archive",matches && self.count==3);
}
@end

static NSWindow *window;
static void display(void) {
    window=[[NSWindow alloc] initWithContentRect:NSMakeRect(150,160,480,300)
          styleMask:NSWindowStyleMaskTitled backing:NSBackingStoreBuffered defer:NO];
    window.title=@"Orchid entry comparison";
    [window makeKeyAndOrderFront:nil];
    [window display];
    mark(@"visible",window.isVisible);
}
int main(int argc,const char **argv) {
    @autoreleasepool {
        NSBundle *bundle=NSBundle.mainBundle;
        NSString *mode=[bundle objectForInfoDictionaryKey:@"OrchidFixture"] ?: @"Loose";
        mark(@"main",YES);
        BOOL manual=[@[@"Loose",@"Plain",@"Attached"] containsObject:mode];
        if (manual) {
            NSApplication *app=NSApplication.sharedApplication;
            mark(@"shared",app!=nil);
            [app setActivationPolicy:NSApplicationActivationPolicyRegular];
            if ([mode isEqual:@"Attached"]) {
                NSMenu *bar=[[NSMenu alloc] initWithTitle:@"Orchid"];
                NSMenuItem *item=[bar addItemWithTitle:@"Orchid" action:nil keyEquivalent:@""];
                NSMenu *file=[[NSMenu alloc] initWithTitle:@"Orchid"];
                [file addItemWithTitle:@"Quit" action:@selector(terminate:) keyEquivalent:@"q"];
                item.submenu=file;
                mark(@"menuMade",bar.numberOfItems==1);
                [app setMainMenu:bar];
                mark(@"menuSet",app.mainMenu==bar);
            }
            [app finishLaunching];
            mark(@"launched",YES);
            display();
            [NSRunLoop.currentRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:2.0]];
            mark(@"finished",window.isVisible);
            [window orderOut:nil];
            return 0;
        }
        if ([mode isEqual:@"Library"]) {
            NSString *path=[bundle.privateFrameworksPath stringByAppendingPathComponent:@"OrchidKit.framework/OrchidKit"];
            void *lib=dlopen(path.fileSystemRepresentation,RTLD_NOW|RTLD_LOCAL);
            Class type=NSClassFromString(@"OrchidKitApplication");
            BOOL ok=lib && type && [type isSubclassOfClass:NSApplication.class];
            mark(@"library",ok);
            if (!ok) return 23;
        }
        [NSNotificationCenter.defaultCenter addObserverForName:NSApplicationDidFinishLaunchingNotification
            object:nil queue:nil usingBlock:^(NSNotification *event) {
            NSString *expected=[bundle objectForInfoDictionaryKey:@"NSPrincipalClass"];
            mark(@"launched",[NSApp isKindOfClass:NSClassFromString(expected)]);
            display();
            dispatch_after(dispatch_time(DISPATCH_TIME_NOW,2*NSEC_PER_SEC),dispatch_get_main_queue(),^{
                mark(@"finished",window.isVisible);
                [NSApp terminate:nil];
            });
        }];
        mark(@"applicationMain",YES);
        return NSApplicationMain(argc,argv);
    }
}
