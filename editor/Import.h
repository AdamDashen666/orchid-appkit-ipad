#import <Foundation/Foundation.h>
@interface OrchidImport : NSObject
// Copy UTF-8 source and Xcode metadata only. Never replace any existing work.
+ (NSString *)copySelection:(NSURL *)url toDocuments:(NSURL *)documents error:(NSError **)error;
@end
