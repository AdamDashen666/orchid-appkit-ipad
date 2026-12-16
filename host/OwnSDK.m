// App-owned dependency samples. No windows are opened and no private API called.
#import <Foundation/Foundation.h>
#import <TargetConditionals.h>
#if UI_CASE
#if TARGET_OS_SIMULATOR
#import <UIKit/UIKit.h>
#define WindowClass UIView
#else
#import <AppKit/AppKit.h>
#define WindowClass NSView
#endif
#endif
int orchid_preflight_control(int value) {
    @autoreleasepool {
        if ([NSString stringWithFormat:@"%d",value].integerValue!=value) return -1;
#if UI_CASE
        if (![WindowClass isSubclassOfClass:NSObject.class]) return -2;
#endif
        return value+1;
    }
}
