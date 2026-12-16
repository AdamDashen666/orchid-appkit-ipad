#import <AppKit/AppKit.h>
#import "../editor/Selection.h"
@interface FilesDelegate : NSObject <NSApplicationDelegate>
@property(strong) NSWindow *window;
@property(strong) NSTextField *status,*result;
@property(strong) NSURL *folder,*fixture;
@property BOOL busy;
@property NSInteger count;
@end
@implementation FilesDelegate
- (void)open:(NSButton *)sender {
    if (self.busy) return;
    self.busy=YES;
    self.status.stringValue=@"Choosing";
    BOOL directory=[sender.identifier isEqual:@"folder"];
    [OrchidSelection chooseFolder:directory start:self.fixture documents:self.folder result:^(NSString *path,NSError *error) {
        self.busy=NO;
        self.count++;
        self.status.stringValue=path?@"Copied":error?@"Failed":@"Cancelled";
        NSLog(@"FILES_RETURN %ld %d %@",(long)self.count,directory,self.status.stringValue);
        if (path) self.result.stringValue=path;
        else if (error) self.result.stringValue=error.localizedDescription;
    }];
}
- (void)applicationDidFinishLaunching:(NSNotification *)note {
    self.folder=[NSFileManager.defaultManager URLsForDirectory:NSDocumentDirectory inDomains:NSUserDomainMask].firstObject;
    if (!NSClassFromString(@"UIApplication")) {
        self.folder=[NSURL fileURLWithPath:[NSTemporaryDirectory() stringByAppendingPathComponent:NSUUID.UUID.UUIDString] isDirectory:YES];
        [NSFileManager.defaultManager createDirectoryAtURL:self.folder withIntermediateDirectories:YES attributes:nil error:NULL];
    }
    if ([NSProcessInfo.processInfo.arguments containsObject:@"--orchid-file-fixture"]) {
        self.fixture=[self.folder URLByAppendingPathComponent:@"Examples" isDirectory:YES];
        NSURL *course=[self.fixture URLByAppendingPathComponent:@"Field Notes" isDirectory:YES];
        [NSFileManager.defaultManager createDirectoryAtURL:course withIntermediateDirectories:YES attributes:nil error:NULL];
        NSData *swift=[@"print(6 * 7)\n" dataUsingEncoding:NSUTF8StringEncoding];
        for (NSURL *file in @[[self.fixture URLByAppendingPathComponent:@"Distance.swift"],[course URLByAppendingPathComponent:@"main.swift"]])
            [swift writeToURL:file options:NSDataWritingWithoutOverwriting error:NULL];
    }
    NSRect rect=NSMakeRect(0,0,710,530);
    self.window=[[NSWindow alloc] initWithContentRect:rect styleMask:NSWindowStyleMaskTitled|NSWindowStyleMaskClosable backing:NSBackingStoreBuffered defer:NO];
    self.window.title=@"Studio Files";
    NSView *content=[[NSView alloc] initWithFrame:rect];
    NSTextField *title=[NSTextField labelWithString:@"Studio   /   Import a local copy"];
    title.identifier=@"brand";
    title.frame=NSMakeRect(34,46,640,50);
    [content addSubview:title];
    self.status=[NSTextField labelWithString:@"Ready"];
    self.status.identifier=@"import-state";
    self.status.frame=NSMakeRect(34,198,600,40);
    [content addSubview:self.status];
    self.result=[NSTextField labelWithString:@"No selection"];
    self.result.identifier=@"import-result";
    self.result.frame=NSMakeRect(34,256,650,54);
    [content addSubview:self.result];
    for (int i=0;i<2;i++) {
        NSButton *select=[NSButton buttonWithTitle:i?@"Choose folder":@"Choose file" target:self action:@selector(open:)];
        select.identifier=i?@"folder":@"file";
        select.frame=NSMakeRect(34+i*201,122,186,46);
        [content addSubview:select];
    }
    self.window.contentView=content;
    [self.window makeKeyAndOrderFront:nil];
    NSLog(@"FILES_WINDOW_READY");
    if (!NSClassFromString(@"UIApplication") && [NSProcessInfo.processInfo.arguments containsObject:@"--mac-panel-check"]) {
        NSOpenPanel *panel=[NSOpenPanel openPanel];
        panel.canChooseFiles=NO;panel.canChooseDirectories=YES;
        if (self.window.visible && !panel.canChooseFiles && panel.canChooseDirectories && !panel.allowsMultipleSelection)
            NSLog(@"FILES_MAC_CONFIGURATION_PASS");
        [NSApp terminate:nil];
    }
}
@end
static FilesDelegate *controller;
int main(int argc,char **argv) {
    @autoreleasepool {
        NSApplication *app=NSApplication.sharedApplication;
        app.delegate=controller=[FilesDelegate new];
        [app run];
    }
    return 0;
}
