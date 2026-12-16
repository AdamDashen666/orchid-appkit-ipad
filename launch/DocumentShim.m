// A deliberately small AppKit document path. Only files already in Documents.
// Compiled into the document launch control. It never opens an arbitrary URL.
@interface NSDocument : NSObject
@property(nonatomic,strong) NSURL *fileURL;
@property(nonatomic,copy) NSString *fileType;
@property(nonatomic,strong) NSMutableArray<NSWindowController *> *controllers;
- (void)addWindowController:(NSWindowController *)controller;
- (void)makeWindowControllers;
- (void)showWindows;
- (BOOL)readFromData:(NSData *)data ofType:(NSString *)type error:(NSError **)error;
@end
@implementation NSDocument
- (instancetype)init {
    if ((self=[super init])) _controllers=[NSMutableArray array];
    return self;
}
- (void)addWindowController:(NSWindowController *)controller {
    if (controller && ![self.controllers containsObject:controller]) [self.controllers addObject:controller];
}
- (NSArray *)windowControllers { return self.controllers.copy; }
- (void)makeWindowControllers {}
- (void)showWindows { for(NSWindowController *w in self.controllers) [w showWindow:self]; }
- (NSString *)displayName { return self.fileURL.lastPathComponent; }
- (BOOL)readFromData:(NSData *)data ofType:(NSString *)type error:(NSError **)error {
    if (error) *error=[NSError errorWithDomain:NSCocoaErrorDomain code:NSFileReadUnknownError userInfo:nil];
    return NO;
}
@end

@interface NSDocumentController : NSObject
@property(nonatomic,strong) NSMutableDictionary<NSString *,NSDocument *> *opened;
@end
@implementation NSDocumentController
+ (instancetype)sharedDocumentController {
    static NSDocumentController *dc=nil;static dispatch_once_t once;
    dispatch_once(&once,^{ dc=[self new];dc.opened=[NSMutableDictionary new]; });
    return dc;
}
- (NSArray *)documents {return self.opened.allValues;}
- (NSDocument *)documentForURL:(NSURL *)url {
    if (!url.isFileURL) return nil;
    return self.opened[url.URLByResolvingSymlinksInPath.path];
}
- (void)openDocumentWithContentsOfURL:(NSURL *)url display:(BOOL)display
            completionHandler:(void (^)(NSDocument *,BOOL,NSError *))completion {
    dispatch_async(dispatch_get_main_queue(),^{
        NSString *base=[NSSearchPathForDirectoriesInDomains(NSDocumentDirectory,NSUserDomainMask,YES).firstObject stringByResolvingSymlinksInPath];
        NSString *path=url.isFileURL?url.URLByResolvingSymlinksInPath.path:nil;
        NSError *invalid=[NSError errorWithDomain:NSCocoaErrorDomain code:NSFileReadInvalidFileNameError userInfo:nil];
        if (!base.length || ![path hasPrefix:[base stringByAppendingString:@"/"]]) { completion(nil,NO,invalid);return; }
        NSDocument *existing=self.opened[path];
        if (existing) {
            if (display) [existing showWindows];
            completion(existing,YES,nil);return;
        }
        NSError *error=nil;
        NSDictionary *props=[NSFileManager.defaultManager attributesOfItemAtPath:path error:&error];
        if (![props.fileType isEqual:NSFileTypeRegular] || props.fileSize>262144) {completion(nil,NO,error?:invalid);return;}
        NSDictionary *definition=nil;
        for (NSDictionary *t in [NSBundle.mainBundle objectForInfoDictionaryKey:@"CFBundleDocumentTypes"]) {
            if ([t[@"CFBundleTypeExtensions"] containsObject:path.pathExtension.lowercaseString]) {definition=t;break;}
        }
        Class candidate=definition?NSClassFromString(definition[@"NSDocumentClass"]):Nil;
        if (![candidate isSubclassOfClass:NSDocument.class]) {completion(nil,NO,invalid);return;}
        NSData *content=[NSData dataWithContentsOfFile:path options:0 error:&error];
        if (!content || content.length>262144) {completion(nil,NO,error?:invalid);return;}
        NSDocument *doc=[candidate new];
        doc.fileURL=[NSURL fileURLWithPath:path];
        doc.fileType=definition[@"CFBundleTypeName"];
        if (![doc readFromData:content ofType:doc.fileType error:&error]) {completion(nil,NO,error?:invalid);return;}
        self.opened[path]=doc;
        if (display) { [doc makeWindowControllers];[doc showWindows]; }
        completion(doc,NO,nil);
    });
}
@end
