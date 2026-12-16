#import <Foundation/Foundation.h>

// Browser input is the bounded list returned by Workspace. Paths identify files
// even when two directories contain identical leaf names. No disk I/O here.
@interface OrchidFileIndex : NSObject
@property(copy, readonly) NSArray<NSDictionary *> *roots;
@property(copy, readonly) NSDictionary<NSString *,NSDictionary *> *byPath;
@property(readonly) NSUInteger leafCount;
- (instancetype)initWithFiles:(NSArray<NSString *> *)files query:(NSString *)query;
- (NSArray<NSDictionary *> *)ancestors:(NSString *)path;
@end
