#import <Foundation/Foundation.h>

// Read explicit source membership in a Swift command-line or iPad application target.
// Never evaluate project scripts, load plugins or fetch dependencies.
@interface OrchidProject : NSObject
@property(nonatomic,copy) NSString *name;
@property(nonatomic,copy) NSArray<NSString *> *paths;
@property(nonatomic,copy) NSString *note;
@property(nonatomic,copy) NSString *overview;
@property(nonatomic) BOOL native;
+ (instancetype)parse:(NSData *)data;
+ (instancetype)parse:(NSData *)data directory:(NSString *)directory;
@end
