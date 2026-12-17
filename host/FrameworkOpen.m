// Fixed reader compiled only for Simulator. Do not call an IDE method,
// change a load command, set a loader override, copy or sign Apple files.
#import <Foundation/Foundation.h>
#import <TargetConditionals.h>
#import <mach-o/dyld.h>
#import <dlfcn.h>
#import <unistd.h>
#if !TARGET_OS_SIMULATOR
#error Test must be built for Simulator
#endif
static BOOL mapped(NSString *file) {
    for (uint32_t i=0;i<_dyld_image_count();i++) {
        const char *p=_dyld_get_image_name(i);
        if (p && [@(p).lastPathComponent isEqual:file.lastPathComponent] &&
            [@(p).stringByResolvingSymlinksInPath isEqual:file]) return YES;
    }
    return NO;
}
static void report(NSDictionary *item) {
    NSData *d=[NSJSONSerialization dataWithJSONObject:item options:NSJSONWritingSortedKeys error:NULL];
    fwrite(d.bytes,1,d.length,stdout);
    fputc('\n',stdout);
    fflush(stdout);
}
int main(int argc,char **argv) {
    @autoreleasepool {
        if (argc!=2) return 2;
        NSString *file=@(argv[1]);
        NSString *name=file.lastPathComponent;
        NSArray *controls=@[@"Control-sim.dylib",@"Control-mac.dylib",@"MissingControl.dylib"];
        BOOL control=[controls containsObject:name];
        if (control) {
            if (![file.stringByDeletingLastPathComponent isEqual:[@(argv[0]) stringByResolvingSymlinksInPath].stringByDeletingLastPathComponent])
                return 3;
        } else {
            if (![file hasPrefix:@"/Applications/Xcode"] || ![file containsString:@".app/Contents/"] ||
                ![file.stringByResolvingSymlinksInPath isEqual:file]) return 4;
#if ORCHID_CLOSURE_FILES
            // Generated from a hash-pinned dependency graph on the same host.
            // A single preinstalled version, fixed absolute paths, no executable.
#include "ClosureFiles.h"
            if (![allowedImages containsObject:file]) return 4;
#else
            NSArray *frameworks=@[@"IDEKit",@"IDEFoundation",@"DVTFoundation",@"DVTKit",
                @"DVTSystemPrerequisites",@"DVTSystemPrerequisitesUI"];
            if (![frameworks containsObject:name] ||
                ![file containsString:[NSString stringWithFormat:@"/%@.framework/",name]]) return 4;
#endif
        }
        BOOL readable=access(file.fileSystemRepresentation,R_OK)==0;
        BOOL before=mapped(file);
        dlerror();
        BOOL pre=dlopen_preflight(file.fileSystemRepresentation);
        dlerror();
        report(@{@"stage":@"before",@"name":name,@"pid":@(getpid()),@"readable":@(readable),
            @"system":NSProcessInfo.processInfo.operatingSystemVersionString,
            @"simulator":@(TARGET_OS_SIMULATOR),@"preflight":@(pre),@"mapped":@(before),
            @"principal":@((BOOL)(NSClassFromString(@"IDEApplication")!=nil))});
        void *h=dlopen(file.fileSystemRepresentation,RTLD_LOCAL|RTLD_NOW);
        const char *detail=dlerror();
        NSString *error=detail?[NSString stringWithUTF8String:detail]:nil;
        BOOL after=mapped(file);
        NSInteger value=0;
        if (control && h) {
            int (*callback)(int)=(int (*)(int))dlsym(h,"orchid_preflight_control");
            if (callback && after) value=callback(41);
        }
        report(@{@"stage":@"after",@"name":name,@"pid":@(getpid()),@"opened":@((BOOL)(h!=NULL)),
             @"mapped":@(after),@"error":error?:@"",@"value":@(value),
             @"principal":@((BOOL)(NSClassFromString(@"IDEApplication")!=nil))});
        // One process per file. No teardown calls into IDE frameworks.
        return 0;
    }
}
