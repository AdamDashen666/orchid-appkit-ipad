#import <AppKit/AppKit.h>
@interface LocalStudioApplication : NSApplication
@end
@implementation LocalStudioApplication
- (instancetype)init {
    if ((self=[super init])) NSLog(@"MENU_PRINCIPAL_PASS");
    return self;
}
@end
@interface StudioMenuDelegate : NSObject <NSApplicationDelegate>
@property(nonatomic,strong) IBOutlet NSMenu *fileCommands;
@property(nonatomic,strong) NSWindow *window;
@property(nonatomic,strong) NSTextField *status;
@property(nonatomic,strong) NSTextView *editor;
@end
@implementation StudioMenuDelegate
- (IBAction)openSample:(id)sender {
    self.editor.string=@"// Sample.swift\nlet values = [4, 7, 12, 19]\nprint(values.reduce(0, +))";
    self.status.stringValue=@"Sample.swift";
    NSLog(@"MENU_OPEN_SAMPLE_PASS");
}
- (IBAction)countLines:(id)sender {
    NSUInteger n=[self.editor.string componentsSeparatedByString:@"\n"].count;
    self.status.stringValue=[NSString stringWithFormat:@"Sample.swift     /     %lu lines",(unsigned long)n];
    NSLog(@"MENU_LINES %lu",(unsigned long)n);
}
- (void)applicationDidFinishLaunching:(NSNotification *)event {
    if (![NSApp isKindOfClass:LocalStudioApplication.class] || self.fileCommands.numberOfItems!=2) { NSLog(@"MENU_INVALID");return; }
    NSMenuItem *first=[self.fileCommands itemAtIndex:0],*second=[self.fileCommands itemAtIndex:1];
    if (first.target!=self || second.target!=self || first.action!=@selector(openSample:) || second.action!=@selector(countLines:) ||
        ![first.keyEquivalent isEqual:@"o"] || ![second.keyEquivalent isEqual:@"l"]) { NSLog(@"MENU_LINKS_INVALID"); return; }
    NSLog(@"MENU_OUTLETS_PASS %@ / %@",first.title,second.title);
    NSRect frame=NSMakeRect(0,0,700,560);
    NSWindow *window=[[NSWindow alloc] initWithContentRect:frame styleMask:NSWindowStyleMaskTitled backing:NSBackingStoreBuffered defer:NO];
    self.window=window;
    window.title=@"Studio Menu";
    NSView *root=[[NSView alloc] initWithFrame:frame];
    NSTextField *title=[NSTextField labelWithString:@"Studio    /    MainMenu.nib"];
    title.identifier=@"brand";
    title.frame=NSMakeRect(30,30,480,56);
    [root addSubview:title];
    self.status=[NSTextField labelWithString:@"Ready"];
    self.status.identifier=@"file";
    self.status.frame=NSMakeRect(30,100,320,48);
    [root addSubview:self.status];
    NSPopUpButton *menu=[[NSPopUpButton alloc] initWithFrame:NSMakeRect(395,100,205,46) pullsDown:NO];
    menu.identifier=@"fileMenu";
    menu.menu=self.fileCommands;
    [root addSubview:menu];
    self.editor=[[NSTextView alloc] initWithFrame:NSMakeRect(30,185,635,330)];
    [root addSubview:self.editor];
    window.contentView=root;
    [window makeKeyAndOrderFront:nil];
    [self.fileCommands performActionForItemAtIndex:0];
    [self.fileCommands performActionForItemAtIndex:1];
    if ([self.status.stringValue hasSuffix:@"3 lines"]) NSLog(@"MENU_CALLBACKS_PASS");
    if (!NSClassFromString(@"UIApplication")) dispatch_async(dispatch_get_main_queue(),^{ [NSApp terminate:nil]; });
}
@end
