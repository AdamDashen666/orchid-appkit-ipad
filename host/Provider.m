// Read only a symbol address from a preinstalled macOS framework.
// No function pointer is ever invoked or serialized.
#import <Foundation/Foundation.h>
#import <TargetConditionals.h>
#import <dlfcn.h>
#import <unistd.h>
#if !TARGET_OS_OSX || TARGET_OS_MACCATALYST
#error macOS only
#endif
int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc!=2) return 10;
        NSString *path=[@(argv[1]) stringByResolvingSymlinksInPath];
        BOOL test=[path.lastPathComponent isEqual:@"ProviderControl.dylib"];
        if (test) {
            if (![path.stringByDeletingLastPathComponent isEqual:
                   [NSFileManager.defaultManager.currentDirectoryPath.stringByResolvingSymlinksInPath
                        stringByAppendingPathComponent:@"work"]]) return 11;
        } else if (![path hasPrefix:@"/Applications/Xcode"] ||
                   ![path hasSuffix:@".app/Contents/SharedFrameworks/DVTSystemPrerequisitesUI.framework/Versions/A/DVTSystemPrerequisitesUI"]) return 12;
        const char *key=test?"OrchidProviderControl":"DVTRunModalFirstLaunchRepair";
        const char *p=path.fileSystemRepresentation;
        BOOL preflight=dlopen_preflight(p);
        dlerror();
        void *handle=dlopen(p,RTLD_NOW|RTLD_LOCAL|RTLD_FIRST);
        const char *failure=handle?NULL:dlerror();
        NSString *message=failure?@(failure):@"";
        void *symbol=handle?dlsym(handle,key):NULL;
        Dl_info detail={0};
        BOOL resolved=symbol && dladdr(symbol,&detail)!=0 && detail.dli_fname;
        BOOL same=resolved && [@(detail.dli_fname).stringByResolvingSymlinksInPath isEqual:path];
        BOOL unexpected=handle && dlsym(handle,"OrchidKnownMissingProviderSymbol")!=NULL;
        NSDictionary *result=@{@"preflight":@(preflight),@"opened":(handle?@YES:@NO),
            @"resolved":@(resolved),@"same":@(same),@"negative":@(unexpected),
            @"name":path.lastPathComponent,@"error":message,@"pid":@(getpid())};
        NSData *data=[NSJSONSerialization dataWithJSONObject:result options:NSJSONWritingSortedKeys error:NULL];
        fwrite(data.bytes,1,data.length,stdout); fputc('\n',stdout); fflush(stdout);
        return 0;
    }
}
