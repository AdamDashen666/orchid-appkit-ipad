#import <Foundation/Foundation.h>

// The Mac editor finds this class only when its iOS bridge is present.
@interface OrchidMachBuilder : NSObject
+ (void)buildSources:(NSDictionary<NSString *,NSString *> *)sources product:(NSString *)product destination:(NSString *)folder
         finished:(void (^)(NSString *file,NSString *log))finish;
@end

@interface OrchidComponentCheck : NSObject
+ (void)inspectComponents:(void (^)(BOOL ready,NSString *summary))completion;
@end
