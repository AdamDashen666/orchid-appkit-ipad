#import <Foundation/Foundation.h>
@interface Workspace : NSObject
@property(copy) NSString *root;
@property(copy) NSString *path;
@property(copy) NSData *baseline;
@property(copy) NSString *failure;
@property(readonly) BOOL isProject;
@property(readonly) BOOL isCollection;
@property(copy) NSArray<NSString *> *projects;
@property(copy) NSDictionary<NSString *,NSData *> *projectMetadata;
@property(copy) NSString *lastCollection;
- (NSString *)workspaceExample;
- (NSString *)chooseProject:(NSString *)path;
@property(readonly) BOOL isNative;
@property(copy) NSString *nativeManifest;
@property(copy) NSString *nativeProduct;
@property(copy) NSData *nativeBaseline;
@property(copy) NSArray *memberPaths;
- (NSString *)nativeExample;
- (NSString *)pulseExample;
- (NSDictionary *)nativeSources:(NSString *)current;
+ (NSArray *)nativeDiagnostics:(NSString *)log sources:(NSDictionary *)source;
- (instancetype)initAt:(NSString *)root;
- (NSArray<NSString *> *)files;
- (NSString *)open:(NSString *)name;
- (NSString *)create:(NSString *)source;
- (BOOL)save:(NSString *)source;
- (NSString *)exportProgram:(NSData *)data;
- (NSDictionary *)taskFor:(NSString *)source mode:(NSString *)mode;
@end
