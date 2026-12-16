// UIKit side of the supported, asynchronous single-selection NSOpenPanel API.
// No hooks, response injection, external file access or persistence here.
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>
@interface NSSavePanel : NSObject
@property(nonatomic,copy) NSURL *directoryURL;
@property(nonatomic,copy) NSURL *URL;
@end
@implementation NSSavePanel
@end
@interface NSOpenPanel : NSSavePanel <UIDocumentPickerDelegate,UIAdaptivePresentationControllerDelegate>
@property(nonatomic) BOOL canChooseFiles,canChooseDirectories,allowsMultipleSelection;
@property(nonatomic,copy) void (^reply)(NSInteger);
@property(nonatomic,weak) UIDocumentPickerViewController *picker;
@end
static NSOpenPanel *activeOrchidPanel;
@implementation NSOpenPanel
+ (instancetype)openPanel {
    NSOpenPanel *panel=[self new];
    panel.canChooseFiles=YES;
    return panel;
}
- (NSArray<NSURL *> *)URLs {return self.URL?@[self.URL]:@[];}
- (void)finish:(NSInteger)status url:(NSURL *)url {
    if (activeOrchidPanel!=self || !self.reply) return;
    void (^callback)(NSInteger)=self.reply;
    self.reply=nil;
    self.URL=url;
    self.picker.delegate=nil;
    self.picker.presentationController.delegate=nil;
    self.picker=nil;
    activeOrchidPanel=nil;
    NSLog(@"ORCHID_OPEN_REPLY %ld",(long)status);
    callback(status);
}
- (void)beginWithCompletionHandler:(void (^)(NSInteger))reply {
    if (!reply) return;
    if (!NSThread.isMainThread || activeOrchidPanel || self.allowsMultipleSelection ||
        (!self.canChooseFiles && !self.canChooseDirectories) || !gRootVC.view.window || gRootVC.presentedViewController) {
        dispatch_async(dispatch_get_main_queue(),^{reply(-1001);});
        return;
    }
    NSMutableArray *types=[NSMutableArray array];
    if (self.canChooseFiles) [types addObject:UTTypeData];
    if (self.canChooseDirectories) [types addObject:UTTypeFolder];
    // Single-file imports are copies. The picker stages them in the app's
    // temporary area. Folders use the coordinator with the selected URL.
    BOOL copyFile=self.canChooseFiles && !self.canChooseDirectories;
    UIDocumentPickerViewController *picker=[[UIDocumentPickerViewController alloc] initForOpeningContentTypes:types asCopy:copyFile];
    if (!picker) { dispatch_async(dispatch_get_main_queue(),^{reply(-1001);}); return; }
    picker.allowsMultipleSelection=NO;
    if (self.directoryURL.isFileURL) picker.directoryURL=self.directoryURL;
    self.URL=nil;
    self.reply=reply;
    self.picker=picker;
    activeOrchidPanel=self;
    picker.delegate=self;
    picker.presentationController.delegate=self;
    [gRootVC presentViewController:picker animated:YES completion:^{
        NSLog(@"ORCHID_OPEN_PRESENTED %d %d",self.canChooseFiles,self.canChooseDirectories);
    }];
    // UIKit may defer presentation of the remote Files controller. An immediate
    // nil presentingViewController is not an error. Only check a still-pending
    // request later and let the normal delegate response take priority.
    __weak NSOpenPanel *weakPanel=self;
    __weak UIDocumentPickerViewController *pending=picker;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,15*NSEC_PER_SEC),dispatch_get_main_queue(),^{
        NSOpenPanel *panel=weakPanel;
        UIDocumentPickerViewController *current=pending;
        if (!panel || activeOrchidPanel!=panel || panel.picker!=current) return;
        if (!current || (!current.presentingViewController && !current.viewIfLoaded.window && !gRootVC.presentedViewController)) {
            NSLog(@"ORCHID_OPEN_NO_PRESENTATION");
            [panel finish:-1001 url:nil];
        }
    });
}
- (void)documentPicker:(UIDocumentPickerViewController *)picker didPickDocumentsAtURLs:(NSArray<NSURL *> *)urls {
    if (self.picker!=picker) return;
    NSLog(@"ORCHID_OPEN_PICK_COUNT %lu",(unsigned long)urls.count);
    if (!urls.count) { [self finish:0 url:nil];return; }
    NSURL *url=urls.count==1 && urls.firstObject.isFileURL?urls.firstObject:nil;
    [self finish:url?1:-1001 url:url];
}
- (void)documentPickerWasCancelled:(UIDocumentPickerViewController *)picker {
    NSLog(@"ORCHID_OPEN_CANCELLED");
    if (self.picker==picker) [self finish:0 url:nil];
}
- (void)presentationControllerDidDismiss:(UIPresentationController *)presentation {
    if (presentation.presentedViewController==self.picker) {
        dispatch_async(dispatch_get_main_queue(),^{[self finish:0 url:nil];});
    }
}
@end
