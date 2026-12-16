#import "FileIndex.h"
@implementation OrchidFileIndex
- (instancetype)initWithFiles:(NSArray<NSString *> *)files query:(NSString *)query {
    if (!(self=[super init])) return nil;
    NSMutableDictionary *byPath=[NSMutableDictionary dictionary];
    NSMutableArray *roots=[NSMutableArray array];
    NSString *needle=[query stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
    NSLocale *locale=[NSLocale localeWithLocaleIdentifier:@"en_US_POSIX"];
    for (NSString *file in files) {
        if (_leafCount>=300) break;
        if (!file.length || file.isAbsolutePath || byPath[file]) continue;
        if (needle.length && [file rangeOfString:needle options:NSCaseInsensitiveSearch|NSDiacriticInsensitiveSearch
                                             range:NSMakeRange(0,file.length) locale:locale].location==NSNotFound) continue;
        NSArray *parts=file.pathComponents;
        if (!parts.count || parts.count>7 || [parts containsObject:@".."] || [parts containsObject:@"."]
            || ![[NSString pathWithComponents:parts] isEqual:file]) continue;
        NSMutableArray *level=roots;
        NSString *path=@"";
        for (NSUInteger i=0;i<parts.count;i++) {
            NSString *part=parts[i];
            path=[path stringByAppendingPathComponent:part];
            if (i+1==parts.count) {
                NSDictionary *leaf=@{@"name":part,@"path":file};
                [level addObject:leaf]; byPath[file]=leaf;
                _leafCount++;
            } else {
                NSDictionary *dir=byPath[path];
                if (!dir) {
                    dir=@{@"name":part,@"path":path,@"children":[NSMutableArray array]};
                    [level addObject:dir];
                    byPath[path]=dir;
                }
                level=dir[@"children"];
                if (!level) break;
            }
        }
    }
    _roots=roots.copy;
    _byPath=byPath.copy;
    return self;
}
- (NSArray *)ancestors:(NSString *)path {
    if (!path || !self.byPath[path]) return @[];
    NSMutableArray *out=[NSMutableArray array];
    for (NSString *p=path.stringByDeletingLastPathComponent;p.length;p=p.stringByDeletingLastPathComponent) {
        NSDictionary *node=self.byPath[p];
        if (!node || !node[@"children"]) return @[];
        [out insertObject:node atIndex:0];
    }
    return out.copy;
}
@end
