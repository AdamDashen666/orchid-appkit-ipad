#import <AppKit/AppKit.h>
#import <dlfcn.h>
int main(int argc, const char **argv) {
    @autoreleasepool {
        NSLog(@"LAB_ENTRY before=%@",NSClassFromString(@"LocalStudioApplication"));
        NSString *path=[NSBundle.mainBundle.privateFrameworksPath stringByAppendingPathComponent:@"StudioKit.framework/StudioKit"];
        if (!dlopen(path.fileSystemRepresentation,RTLD_NOW | RTLD_LOCAL)) {
            NSLog(@"LAB_ENTRY unavailable %s",dlerror());return 2;
        }
        if (!NSClassFromString(@"LocalStudioApplication")) return 3;
        NSLog(@"LAB_ENTRY loaded framework");
        return NSApplicationMain(argc,argv);
    }
}
