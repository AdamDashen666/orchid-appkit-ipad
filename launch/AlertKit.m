#import <AppKit/AppKit.h>
#import <objc/runtime.h>
#include <stdlib.h>

static BOOL compareAlertStyle(void) {
    Method reader=class_getInstanceMethod(NSAlert.class,@selector(alertStyle));
    Method writer=class_getInstanceMethod(NSAlert.class,@selector(setAlertStyle:));
    if (!reader || !writer || method_getNumberOfArguments(writer)!=3) return NO;
    char *out=method_copyReturnType(reader);
    char *in=method_copyArgumentType(writer,2);
    if (!out || !in) { free(out);free(in);return NO; }
    NSAlert *test=[NSAlert new];
    NSAlertStyle choices[]={NSAlertStyleWarning,NSAlertStyleInformational,NSAlertStyleCritical};
    BOOL valid=YES;
    for (int i=0;i<3;i++) {
        test.alertStyle=choices[i];
        if (test.alertStyle!=choices[i]) valid=NO;
    }
    NSLog(@"ALERT_STYLE_RESULT %s %s %s %d",out,in,@encode(NSAlertStyle),(int)valid);
    free(out);
    free(in);
    return valid;
}
@interface LocalStudioApplication : NSApplication
@end
@implementation LocalStudioApplication
@end

@interface StudioMenuDelegate : NSObject <NSApplicationDelegate>
@property(strong) IBOutlet NSMenu *fileCommands;
@property(strong) NSWindow *window;
@property(strong) NSTextField *status;
@property(strong) NSTextView *source;
@property(strong) NSAlert *active;
@property NSInteger count;
@property BOOL automatic;
@end
@implementation StudioMenuDelegate
- (IBAction)openSample:(id)sender {
    self.source.string=@"// Distance.swift\nlet trail = 6 * 7\nprint(trail)";
    self.status.stringValue=@"Distance.swift  ·  3 lines";
    NSLog(@"ALERT_DOCUMENT_OPENED");
}
- (IBAction)countLines:(id)sender {
    self.status.stringValue=[NSString stringWithFormat:@"%lu lines",(unsigned long)[self.source.string componentsSeparatedByString:@"\n"].count];
}
- (void)next:(id)sender {
    if (self.active) return;
    NSAlert *alert=[NSAlert new];
    self.active=alert;
    alert.alertStyle=NSAlertStyleInformational;
    if (alert.alertStyle!=NSAlertStyleInformational) return;
    alert.messageText=@"Open Distance.swift?";
    alert.informativeText=@"View the local sample in this window.";
    [alert addButtonWithTitle:@"Open sample"];
    [alert addButtonWithTitle:@"Keep current"];
    if (alert.buttons.count!=2) { NSLog(@"ALERT_INVALID_BUTTONS"); return; }
    [alert beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse response){
        self.active=nil;
        if (response==NSAlertFirstButtonReturn) [self.fileCommands performActionForItemAtIndex:0];
        else if (response==NSAlertSecondButtonReturn) self.status.stringValue=@"Kept current file";
        else { self.status.stringValue=@"No selection"; return; }
        self.count++;
        NSLog(@"ALERT_CLIENT_CALLBACK %ld %ld %@",(long)self.count,(long)response,self.status.stringValue);
        if (!self.automatic) return;
        if (self.count==1 && response==NSAlertSecondButtonReturn && !self.source.string.length)
            dispatch_after(dispatch_time(DISPATCH_TIME_NOW,600*NSEC_PER_MSEC),dispatch_get_main_queue(),^{ [self next:nil]; });
        else if (self.count==2 && response==NSAlertFirstButtonReturn && [self.source.string containsString:@"6 * 7"]) {
            NSLog(@"DESKTOP_SHEETS_PASS cancel open");
            [NSApp terminate:nil];
        }
    }];
    if (self.automatic) {
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW,900*NSEC_PER_MSEC),dispatch_get_main_queue(),^{
            if (self.active==alert && alert.window.visible) [alert.buttons[self.count==0?1:0] performClick:nil];
        });
    }
}
- (void)applicationDidFinishLaunching:(NSNotification *)event {
    if (![NSApp isKindOfClass:LocalStudioApplication.class] || self.fileCommands.numberOfItems!=2 ||
        [self.fileCommands itemAtIndex:0].target!=self || [self.fileCommands itemAtIndex:0].action!=@selector(openSample:)) return;
    if (NSApp!=[NSApplication sharedApplication]) return;
    if (!compareAlertStyle()) return;
    if (NSClassFromString(@"UIApplication")) {
        NSAlert *unsupported=[NSAlert new];
        unsupported.messageText=@"Synchronous confirmation";
        unsupported.informativeText=@"This path must abort without assuming approval.";
        [unsupported addButtonWithTitle:@"Accept"];
        NSModalResponse reply=[unsupported runModal];
        if (reply!=NSModalResponseAbort || ![unsupported.messageText isEqual:@"Synchronous confirmation"] ||
            ![unsupported.informativeText hasSuffix:@"approval."]) return;
        NSLog(@"ALERT_NO_IMPLICIT_ACCEPT %ld",(long)reply);
    }
    self.automatic=!NSClassFromString(@"UIApplication") && [NSProcessInfo.processInfo.arguments containsObject:@"--orchid-sheet-test"];
    self.window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,710,540) styleMask:NSWindowStyleMaskTitled|NSWindowStyleMaskClosable backing:NSBackingStoreBuffered defer:NO];
    self.window.title=@"Studio Sheets";
    NSView *content=[[NSView alloc] initWithFrame:NSMakeRect(0,0,710,540)];
    NSTextField *title=[NSTextField labelWithString:@"Studio   /   Local files"];
    title.identifier=@"brand";
    title.frame=NSMakeRect(34,36,610,50);
    [content addSubview:title];
    self.status=[NSTextField labelWithString:@"No document"];
    self.status.identifier=@"sheet-result";
    self.status.frame=NSMakeRect(34,108,380,44);
    [content addSubview:self.status];
    NSButton *ask=[NSButton buttonWithTitle:@"Choose file" target:self action:@selector(next:)];
    ask.identifier=@"sheet-open";
    ask.frame=NSMakeRect(477,108,176,44);
    [content addSubview:ask];
    self.source=[[NSTextView alloc] initWithFrame:NSMakeRect(34,182,619,316)];
    self.source.editable=NO;
    [content addSubview:self.source];
    self.window.contentView=content;
    [self.window makeKeyAndOrderFront:nil];
    NSLog(@"ALERT_WINDOW_READY");
    if (self.automatic) dispatch_async(dispatch_get_main_queue(),^{ [self next:nil]; });
}
@end
