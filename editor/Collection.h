#import <Foundation/Foundation.h>

// Resolve a bounded, local subset of contents.xcworkspacedata.
// All results are relative to the directory that contains the workspace.
@interface OrchidCollection : NSObject
+ (NSArray<NSString *> *)projects:(NSData *)data;
@end
