// Query dyld's normal preflight API on the hosted Mac. Do not dlopen Apple
// framework files, run constructors, alter search paths, or write into apps.
#import <Foundation/Foundation.h>
#import <mach-o/dyld.h>
#import <TargetConditionals.h>
#import <dlfcn.h>
#import <unistd.h>

static BOOL sameImage(NSString *file) {
    NSString *full=file.stringByResolvingSymlinksInPath;
    for (uint32_t i=0;i<_dyld_image_count();i++) {
        const char *p=_dyld_get_image_name(i);
        if (p && [@(p).lastPathComponent isEqual:file.lastPathComponent] &&
            [@(p).stringByResolvingSymlinksInPath isEqual:full]) return YES;
    }
    return NO;
}
int main(int argc,char **argv) {
    @autoreleasepool {
        if (argc<2 || argc>38) return 2;
        NSMutableArray *checks=[NSMutableArray array];
        NSString *system=NSProcessInfo.processInfo.operatingSystemVersionString;
        for (int i=1;i<argc;i++) {
            const char *path=argv[i];
            NSString *file=@(path);
            BOOL before=sameImage(file);
            BOOL readable=access(path,R_OK)==0;
            dlerror();
            bool supported=dlopen_preflight(path);
            const char *error=dlerror();
            NSString *errorString=error?[NSString stringWithUTF8String:error]:nil;
            BOOL after=sameImage(file);
            [checks addObject:@{@"name":file.lastPathComponent,@"readable":@(readable),@"preflight":@(supported),
                @"loadedBefore":@(before),@"loadedAfter":@(after),@"error":errorString?:@""}];
        }
        NSDictionary *result=@{@"system":system,@"checks":checks,@"simulator":@(TARGET_OS_SIMULATOR)};
        NSData *json=[NSJSONSerialization dataWithJSONObject:result options:NSJSONWritingSortedKeys error:NULL];
        if (!json || fwrite(json.bytes,1,json.length,stdout)!=json.length) return 3;
        fputc('\n',stdout);
    }
    return 0;
}
