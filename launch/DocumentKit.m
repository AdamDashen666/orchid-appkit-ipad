#import <AppKit/AppKit.h>
@interface LocalStudioApplication : NSApplication
@end
@implementation LocalStudioApplication
- (instancetype)init {
    if ((self=[super init])) NSLog(@"LAB_ENTRY selected principal %@",NSStringFromClass(self.class));
    return self;
}
@end
@interface LocalTextDocument : NSDocument
@property(nonatomic,copy) NSString *source;
@end
@implementation LocalTextDocument
- (BOOL)readFromData:(NSData *)data ofType:(NSString *)type error:(NSError **)error {
    self.source=[[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
    return self.source!=nil;
}
- (void)makeWindowControllers {
    NSRect frame=NSMakeRect(0,0,720,600);
    NSWindow *window=[[NSWindow alloc] initWithContentRect:frame styleMask:NSWindowStyleMaskTitled backing:NSBackingStoreBuffered defer:NO];
    [self addWindowController:[[NSWindowController alloc] initWithWindow:window]];
    window.title=self.displayName;
    NSView *root=[[NSView alloc] initWithFrame:frame];
    NSTextField *title=[NSTextField labelWithString:self.displayName];
    title.identifier=@"brand"; title.frame=NSMakeRect(30,40,620,50);
    [root addSubview:title];
    NSTextField *note=[NSTextField labelWithString:@"StudioKit   /   NSDocumentController   /   NSDocument"];
    note.identifier=@"placeInfo";note.frame=NSMakeRect(30,95,710,38);
    [root addSubview:note];
    NSTextView *text=[[NSTextView alloc] initWithFrame:NSMakeRect(30,155,695,410)];
    text.string=self.source;text.editable=NO;
    [root addSubview:text];
    window.contentView=root;
}
@end
@interface LocalStudioDelegate : NSObject <NSApplicationDelegate>
@end
@implementation LocalStudioDelegate
- (void)applicationDidFinishLaunching:(NSNotification *)notification {
    if (![NSApp isKindOfClass:LocalStudioApplication.class]) return;
    NSString *base=NSSearchPathForDirectoriesInDomains(NSDocumentDirectory,NSUserDomainMask,YES).firstObject;
    NSURL *url=[NSURL fileURLWithPath:[base stringByAppendingPathComponent:@"Trip.swift"]];
    NSString *source=@"// Trip.swift\n\nlet hikes = [4, 7, 12, 19]\nlet km = hikes.reduce(0, +)\nprint(\"Total: \\(km) km\")\n";
    if (![NSFileManager.defaultManager fileExistsAtPath:url.path])
        [[source dataUsingEncoding:NSUTF8StringEncoding] writeToURL:url options:NSDataWritingWithoutOverwriting error:nil];
    NSDocumentController *dc=NSDocumentController.sharedDocumentController;
    [dc openDocumentWithContentsOfURL:url display:YES completionHandler:^(NSDocument *doc,BOOL open,NSError *error){
        if (![doc isKindOfClass:LocalTextDocument.class] || open || error || ![[(LocalTextDocument *)doc source] isEqual:source]) {
            NSLog(@"DOCUMENT_OPEN_FAILED %@",error);return;
        }
        NSLog(@"DOCUMENT_READ_PASS %@ windows=%lu",doc.displayName,(unsigned long)doc.windowControllers.count);
        [dc openDocumentWithContentsOfURL:url display:NO completionHandler:^(NSDocument *again,BOOL existed,NSError *repeatError){
            if (again!=doc || !existed || repeatError || dc.documents.count!=1 || [dc documentForURL:url]!=doc) return;
            NSLog(@"DOCUMENT_REUSE_PASS");
            [dc openDocumentWithContentsOfURL:NSBundle.mainBundle.bundleURL display:NO completionHandler:^(NSDocument *invalid,BOOL duplicate,NSError *refused){
                if (!invalid && refused && dc.documents.count==1) NSLog(@"DOCUMENT_BOUNDARY_PASS");
            }];
        }];
    }];
}
@end
