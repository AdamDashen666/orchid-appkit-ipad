// Simulator control only. No service registration or emulation.
#import <Foundation/Foundation.h>
@interface SMAppService : NSObject
+ (instancetype)mainAppService;
@end
@implementation SMAppService
+ (instancetype)mainAppService {
    NSLog(@"CONTROL ServiceManagement is unavailable");
    return nil;
}
@end
