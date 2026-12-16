// Observe only this CI runner's selected desktop Xcode process. No screen capture or input.
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
int main(int argc,char **argv) { @autoreleasepool {
    if (argc!=2) return 2;
    int pid=atoi(argv[1]);
    NSArray *windows=CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly,kCGNullWindowID));
    NSMutableArray *records=[NSMutableArray array];
    for (NSDictionary *item in windows) {
        if ([item[(id)kCGWindowOwnerPID] intValue]!=pid || [item[(id)kCGWindowLayer] intValue]!=0) continue;
        NSString *title=item[(id)kCGWindowName];
        NSDictionary *b=item[(id)kCGWindowBounds];
        [records addObject:@{@"sample":@([title containsString:@"TrailStats"]),@"named":@(title.length>0),
           @"width":b[@"Width"]?:@0,@"height":b[@"Height"]?:@0}];
    }
    NSData *data=[NSJSONSerialization dataWithJSONObject:records options:0 error:nil];
    fwrite(data.bytes,1,data.length,stdout);
    return 0;
}}
