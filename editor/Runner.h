#import <AppKit/AppKit.h>

@interface OrchidRunner : NSObject
@property (nonatomic,readonly) BOOL busy;
- (instancetype)initWithHost:(NSView *)host;
- (void)start:(NSDictionary *)job
     progress:(void (^)(NSString *phase,NSString *detail))step
   completion:(void (^)(NSDictionary *result))finish;
- (void)stop;
- (void)dispose;
@end
