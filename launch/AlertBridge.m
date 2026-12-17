// A narrow, explicit NSAlert bridge for our own AppKit clients. UIKit presents
// asynchronously. Never fabricate an affirmative answer to a modal question.
@interface NSAlert : NSObject
@property(nonatomic,copy) NSString *messageText,*informativeText;
// The 0.15.2 build used a signed word. The opt-in comparison rebuild
// keeps that control and checks the unsigned encoding of macOS NSAlertStyle.
#if defined(ORCHID_MATCH_ALERT_STYLE)
@property(nonatomic) NSUInteger alertStyle;
#else
@property(nonatomic) NSInteger alertStyle;
#endif
@property(nonatomic,strong) NSMutableArray<NSButton *> *actions;
@property(nonatomic,readonly) NSArray<NSButton *> *buttons;
@property(nonatomic) BOOL presenting;
@end
@implementation NSAlert
- (instancetype)init {
    if ((self=[super init])) _actions=[NSMutableArray array];
    return self;
}
- (NSButton *)addButtonWithTitle:(NSString *)title {
    if (self.presenting || !title.length || self.actions.count>=8) return nil;
    NSButton *b=[NSButton buttonWithTitle:title target:nil action:NULL];
    [self.actions addObject:b];
    return b;
}
- (NSArray *)buttons {return self.actions.copy;}
- (NSInteger)runModal {
    NSLog(@"ORCHID_MODAL_UNSUPPORTED abort");
    return -1001; // NSModalResponseAbort on macOS.
}
- (void)beginSheetModalForWindow:(NSWindow *)window completionHandler:(void (^)(NSInteger))handler {
    if (!NSThread.isMainThread || !window || !window.contentView.hostView.window ||
        self.presenting || !gRootVC.view.window || gRootVC.presentedViewController) {
        dispatch_async(dispatch_get_main_queue(),^{ if (handler) handler(-1001); });
        return;
    }
    if (!self.actions.count) [self addButtonWithTitle:@"OK"];
    self.presenting=YES;
    UIAlertController *sheet=[UIAlertController alertControllerWithTitle:self.messageText ?: @""
        message:self.informativeText preferredStyle:UIAlertControllerStyleAlert];
    sheet.modalInPresentation=YES;
    [self.actions enumerateObjectsUsingBlock:^(NSButton *b,NSUInteger i,BOOL *stop) {
        UIAlertAction *item=[UIAlertAction actionWithTitle:b.title style:UIAlertActionStyleDefault handler:^(UIAlertAction *action){
            if (!self.presenting) return;
            self.presenting=NO;
            NSInteger reply=(NSInteger)i+1000;
            NSLog(@"ORCHID_SHEET_RESPONSE %ld",(long)reply);
            if (handler) handler(reply);
        }];
        [sheet addAction:item];
    }];
    [gRootVC presentViewController:sheet animated:YES completion:^{ NSLog(@"ORCHID_SHEET_VISIBLE %lu",(unsigned long)sheet.actions.count); }];
}
@end
