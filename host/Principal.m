// This is a disposable macOS client. It never sends messages to an IDE class.
// The loader can run initializers. Only public runtime metadata is recorded.
#import <AppKit/AppKit.h>
#import <TargetConditionals.h>
#import <objc/runtime.h>
#import <dlfcn.h>
#import <mach-o/dyld.h>
#import <unistd.h>
#include <stdio.h>
#if !TARGET_OS_OSX || TARGET_OS_MACCATALYST
#error macOS only
#endif

#ifdef PRINCIPAL_CONTROL
@interface OrchidPrincipal : NSApplication
@end
@implementation OrchidPrincipal
@end
#else
static void emit(NSDictionary *record) {
    NSData *json=[NSJSONSerialization dataWithJSONObject:record options:NSJSONWritingSortedKeys error:nil];
    if (!json.length || json.length>200000) _exit(21);
    fputs("PRINCIPAL_OBSERVATION ",stdout);
    fwrite(json.bytes,1,json.length,stdout);
    fputc('\n',stdout);
    fflush(stdout);
}
static NSString *scoped(const char *p,NSString *root) {
    if (!p) return @"";
    NSString *s=[@(p) stringByResolvingSymlinksInPath];
    return [s hasPrefix:root] ? [s substringFromIndex:root.length] : s.lastPathComponent;
}
static NSDictionary *state(NSString *stage,NSString *root,const char *name) {
    Class type=objc_lookUpClass(name);
    NSMutableArray *chain=[NSMutableArray array];
    for (Class k=type;k && chain.count<32;k=class_getSuperclass(k)) {
        [chain addObject:@{@"class":@(class_getName(k)),@"image":scoped(class_getImageName(k),root)}];
    }
    NSMutableSet *found=[NSMutableSet set];
    uint32_t limit=_dyld_image_count();
    for (uint32_t i=0;i<limit;i++) {
        const char *s=_dyld_get_image_name(i);
        if (!s || ![@(s) hasPrefix:root]) continue;
        NSString *entry=scoped(s,root);
        if (entry.length) [found addObject:entry];
    }
    return @{@"stage":stage,@"pid":@(getpid()),@"chain":chain,
             @"images":[found.allObjects sortedArrayUsingSelector:@selector(compare:)],
             @"appkit":@((BOOL)(objc_lookUpClass("NSApplication")!=Nil))};
}
int main(int argc,char **argv) {
    @autoreleasepool {
        if (argc!=2) return 10;
        if (![NSApplication class]) return 12;
        NSString *file=[@(argv[1]) stringByResolvingSymlinksInPath];
        NSString *local=[NSFileManager.defaultManager.currentDirectoryPath.stringByResolvingSymlinksInPath
                         stringByAppendingString:@"/work/"];
        BOOL test=[file isEqual:[local stringByAppendingString:@"OrchidPrincipal.dylib"]];
        NSString *end=@"Frameworks/IDEKit.framework/Versions/A/IDEKit";
        if (!test && (![file hasPrefix:@"/Applications/Xcode"] ||
                      ![file hasSuffix:[@".app/Contents/" stringByAppendingString:end]])) return 11;
        NSString *root=test?local:[file substringToIndex:file.length-end.length];
        const char *principal=test?"OrchidPrincipal":"IDEApplication";
        const char *symbol=test?"OBJC_CLASS_$_OrchidPrincipal":"OBJC_CLASS_$_IDEApplication";
        emit(state(@"before",root,principal));
        dlerror();
        BOOL allowed=dlopen_preflight(file.fileSystemRepresentation);
        NSMutableDictionary *pre=[state(@"preflight",root,principal) mutableCopy];
        pre[@"accepted"]=@(allowed);
        emit(pre);
        dlerror();
        void *handle=dlopen(file.fileSystemRepresentation,RTLD_NOW|RTLD_LOCAL);
        const char *err=dlerror();
        NSString *message=(!handle && err)?@(err):@"";
        void *address=handle?dlsym(handle,symbol):NULL;
        Dl_info info={0};
        BOOL same=address && dladdr(address,&info) && info.dli_fname &&
            [[@(info.dli_fname) stringByResolvingSymlinksInPath] isEqual:file];
        Class klass=objc_lookUpClass(principal);
        NSMutableDictionary *after=[state(@"after",root,principal) mutableCopy];
        after[@"opened"]=@((BOOL)(handle!=NULL));
        after[@"address"]=@((BOOL)(address!=NULL));
        after[@"sameImage"]=@(same);
        after[@"sameClass"]=@((BOOL)(address && address==(__bridge void *)klass));
        after[@"error"]=message;
        emit(after);
        return 0;
    }
}
#endif
