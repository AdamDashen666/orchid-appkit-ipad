#import "FileIndex.h"
#define check(expr) do { if (!(expr)) {NSLog(@"index test failed on line %d",__LINE__);return 1;} } while(0)
int main(void) {
    @autoreleasepool {
        NSArray *files=@[@"Demo/Sources/main.swift",@"Demo/Resources/résumé.txt",@"Demo/Tests/main.swift",
                         @"Demo/Demo.xcodeproj",@"工程/模块/接口.h",@"工程/模块/接口.h",@"Root.xcworkspace",
                         @"/abs.swift",@"../../x.m",@"a/./b.swift",@"a//b.swift",@"a/b/c/d/e/f/g/h.swift"];
        OrchidFileIndex *all=[[OrchidFileIndex alloc] initWithFiles:files query:@""];
        check(all.leafCount==6 && all.roots.count==3);
        NSArray *parent=[all ancestors:@"Demo/Tests/main.swift"];
        check(parent.count==2 && parent[0]==all.byPath[@"Demo"] && parent[1]==all.byPath[@"Demo/Tests"]);
        check([all ancestors:@"Root.xcworkspace"].count==0 && [all ancestors:@"missing"].count==0);
        check(!all.byPath[@"Demo/Demo.xcodeproj"][@"children"]);
        OrchidFileIndex *swift=[[OrchidFileIndex alloc] initWithFiles:files query:@"  MAIN.swift "];
        check(swift.leafCount==2 && swift.byPath.count==5 && !swift.byPath[@"Demo/Resources"]);
        check(swift.byPath[@"Demo/Sources/main.swift"]!=swift.byPath[@"Demo/Tests/main.swift"]);
        check([[OrchidFileIndex alloc] initWithFiles:files query:@"resume"].leafCount==1);
        check([[OrchidFileIndex alloc] initWithFiles:files query:@"模块/接"].leafCount==1);
        check([[OrchidFileIndex alloc] initWithFiles:files query:@"unknown"].roots.count==0);
        NSMutableArray *large=[NSMutableArray array];
        for (int i=0;i<370;i++) [large addObject:[NSString stringWithFormat:@"Set%d/a/b/c/d/e/main.swift",i]];
        OrchidFileIndex *limit=[[OrchidFileIndex alloc] initWithFiles:large query:@""];
        check(limit.leafCount==300 && limit.byPath.count==2100);
        NSLog(@"FILE_INDEX_PASS nested paths, duplicates, unicode, filtering and 2100 nodes");
    }
    return 0;
}
