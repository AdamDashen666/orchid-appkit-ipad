// Invoke only Product > Build for the known TrailStats workspace on a hosted lab Mac.
// Never press keys or act on dialogs. Refuse unrelated windows or ambiguous choices.
#import <AppKit/AppKit.h>
#import <ApplicationServices/ApplicationServices.h>
#import "Panel.h"

static id uniqueChild(AXUIElementRef parent,NSString *role,NSString *title) {
    id found=nil;
    for (id raw in field(parent,kAXChildrenAttribute)) {
        AXUIElementRef e=(__bridge AXUIElementRef)raw;
        if (![field(e,kAXRoleAttribute) isEqual:role]) continue;
        if (title && ![field(e,kAXTitleAttribute) isEqual:title]) continue;
        if (found) return nil;
        found=raw;
    }
    return found;
}
int main(int argc,char **argv) { @autoreleasepool {
    if (argc!=3 || ![NSProcessInfo.processInfo.environment[@"GITHUB_ACTIONS"] isEqual:@"true"] ||
        !AXIsProcessTrusted()) return 2;
    pid_t pid=atoi(argv[1]);
    NSRunningApplication *client=[NSRunningApplication runningApplicationWithProcessIdentifier:pid];
    if (!client.active || ![client.bundleIdentifier isEqual:@"com.apple.dt.Xcode"]) return 3;
    AXUIElementRef app=AXUIElementCreateApplication(pid);
    AXUIElementSetMessagingTimeout(app,2);
    id win=field(app,kAXFocusedWindowAttribute);
    if (!win) return 4;
    AXUIElementRef w=(__bridge AXUIElementRef)win;
    NSString *title=field(w,kAXTitleAttribute);
    if (![title containsString:@"TrailStats"] || [field(w,kAXModalAttribute) boolValue]) return 5;
    NSMutableSet *keys=[NSMutableSet set];
    int budget=480;
    inspect(w,0,&budget,[NSMutableDictionary dictionary],keys);
    if (![keys containsObject:@"sample-main-swift"] && ![keys containsObject:@"sample-distance-swift"]) return 6;
    id bar=field(app,kAXMenuBarAttribute);
    if (!bar) return 7;
    id product=uniqueChild((__bridge AXUIElementRef)bar,@"AXMenuBarItem",@"Product");
    if (!product) return 8;
    AXUIElementRef item=(__bridge AXUIElementRef)product;
    int status=-1;
    if (!strcmp(argv[2],"display")) {
        status=AXUIElementPerformAction(item,kAXPressAction);
    } else if (!strcmp(argv[2],"build")) {
        id menu=uniqueChild(item,@"AXMenu",nil);
        if (!menu) return 9;
        id command=uniqueChild((__bridge AXUIElementRef)menu,@"AXMenuItem",@"Build");
        if (!command) return 10;
        AXUIElementRef action=(__bridge AXUIElementRef)command;
        if (![field(action,kAXEnabledAttribute) boolValue]) return 11;
        status=AXUIElementPerformAction(action,kAXPressAction);
    }
    CFRelease(app);
    return status==kAXErrorSuccess?0:12;
}}
