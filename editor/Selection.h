#import <Foundation/Foundation.h>
@interface OrchidSelection : NSObject
+ (void)chooseFolder:(BOOL)folder start:(NSURL *)start documents:(NSURL *)documents
              result:(void (^)(NSString *path,NSError *error))done;
@end
