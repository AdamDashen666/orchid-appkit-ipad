#import <AppKit/AppKit.h>

@interface OrchidSidebar : NSView
@property(copy) BOOL (^canOpen)(void);
@property(copy) void (^openPath)(NSString *);
- (void)refresh:(NSArray<NSString *> *)files selected:(NSString *)path;
- (BOOL)selfTest;
@end
