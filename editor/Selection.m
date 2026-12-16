#import <AppKit/AppKit.h>
#import "Selection.h"
#import "Import.h"
@implementation OrchidSelection
+ (void)chooseFolder:(BOOL)folder start:(NSURL *)start documents:(NSURL *)documents
              result:(void (^)(NSString *path,NSError *error))done {
    NSOpenPanel *panel=[NSOpenPanel openPanel];
    panel.canChooseFiles=!folder;
    panel.canChooseDirectories=folder;
    panel.allowsMultipleSelection=NO;
    if (start) panel.directoryURL=start;
    [panel beginWithCompletionHandler:^(NSModalResponse response) {
        // In the app's own container accessing the scope may legitimately
        // return NO. The coordinator and descriptor checks enforce actual access.
        NSLog(@"ORCHID_PANEL_RESPONSE %ld",(long)response);
        if (response==NSModalResponseCancel) { done(nil,nil);return; }
        NSURL *url=panel.URL;
        if (response!=NSModalResponseOK || !url.isFileURL || panel.URLs.count!=1) {
            done(nil,[NSError errorWithDomain:@"OrchidSelection" code:1 userInfo:@{NSLocalizedDescriptionKey:@"无法打开系统文件选择器"}]);
            return;
        }
        BOOL scoped=[url startAccessingSecurityScopedResource];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
            @autoreleasepool {
                __block NSString *created=nil;
                __block NSError *problem=nil;
                NSError *coordination=nil;
                @try {
                    NSFileCoordinator *reader=[[NSFileCoordinator alloc] initWithFilePresenter:nil];
                    [reader coordinateReadingItemAtURL:url options:NSFileCoordinatorReadingWithoutChanges error:&coordination
                        byAccessor:^(NSURL *item){
                            BOOL actual=NO;
                            if (![NSFileManager.defaultManager fileExistsAtPath:item.path isDirectory:&actual] || actual!=folder) {
                                problem=[NSError errorWithDomain:@"OrchidSelection" code:2 userInfo:@{NSLocalizedDescriptionKey:@"所选项目不可用或类型不符"}];
                                return;
                            }
                            created=[OrchidImport copySelection:item toDocuments:documents error:&problem];
                        }];
                } @finally {
                    if (scoped) [url stopAccessingSecurityScopedResource];
                }
                NSError *error=problem ?: coordination;
                if (!created && !error) error=[NSError errorWithDomain:@"OrchidSelection" code:3 userInfo:@{NSLocalizedDescriptionKey:@"文件提供方没有返回内容"}];
                dispatch_async(dispatch_get_main_queue(),^{
                    NSLog(@"ORCHID_COORDINATED_IMPORT folder=%d scope=%d success=%d",folder,scoped,created!=nil);
                    done(created,error);
                });
            }
        });
    }];
}
@end
