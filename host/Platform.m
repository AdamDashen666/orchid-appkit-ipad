// Build the same source once for macOS and once for the simulator.
// Emit no identifiers or environment values.
#import <Foundation/Foundation.h>
#import <TargetConditionals.h>
#import <mach-o/dyld.h>
#import <unistd.h>
static BOOL image(NSString *leaf) {
    for (uint32_t i=0;i<_dyld_image_count();i++) {
        const char *path=_dyld_get_image_name(i);
        if (path && [[@(path) lastPathComponent] isEqual:leaf]) return YES;
    }
    return NO;
}
int main(void) {
    @autoreleasepool {
        NSString *system=NSProcessInfo.processInfo.operatingSystemVersionString;
        NSDictionary *record=@{@"target":TARGET_OS_SIMULATOR?@"simulator":@"macos",
            @"system":system,@"pid":@(getpid()),
            @"foundationFromRuntime":@([[NSBundle bundleForClass:NSObject.class].bundlePath containsString:@".simruntime/"] ||
                                       [[NSBundle bundleForClass:NSString.class].bundlePath containsString:@".simruntime/"]),
            @"hostAppKit":@(image(@"AppKit")),@"UIKit":@(image(@"UIKit") || image(@"UIKitCore")),
            @"simulatorLoader":@(image(@"dyld_sim")),@"hasSimulatorKey":@(getenv("SIMULATOR_UDID")!=NULL)};
        puts([[[NSString alloc] initWithData:[NSJSONSerialization dataWithJSONObject:record options:0 error:NULL]
                                  encoding:NSUTF8StringEncoding] UTF8String]);
    }
    return 0;
}
