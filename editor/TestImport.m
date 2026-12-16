#import "Import.h"
#import "Workspace.h"
#import <string.h>
#define demand(condition) do { if (!(condition)) { NSLog(@"IMPORT_FAIL %d",__LINE__); return 1; } } while(0)
static NSURL *child(NSURL *u,NSString *p) {return [u URLByAppendingPathComponent:p];}
static void put(NSURL *u,NSString *p,NSData *content) {
    NSURL *file=child(u,p);
    NSFileManager *fm=NSFileManager.defaultManager;
    if (![fm createDirectoryAtURL:file.URLByDeletingLastPathComponent withIntermediateDirectories:YES attributes:nil error:NULL] ||
        ![content writeToURL:file options:NSDataWritingWithoutOverwriting error:NULL]) exit(8);
}
static BOOL invalid(NSURL *from,NSURL *dest) {
    NSError *error=nil;
    NSFileManager *fm=NSFileManager.defaultManager;
    NSSet *first=[NSSet setWithArray:[fm contentsOfDirectoryAtPath:dest.path error:NULL]];
    NSString *created=[OrchidImport copySelection:from toDocuments:dest error:&error];
    NSSet *after=[NSSet setWithArray:[fm contentsOfDirectoryAtPath:dest.path error:NULL]];
    return !created && error && [after isEqual:first];
}
int main(int argc,const char *argv[]) {
    @autoreleasepool {
        NSFileManager *fm=NSFileManager.defaultManager;
        NSURL *tmp=child([NSURL fileURLWithPath:NSTemporaryDirectory() isDirectory:YES],NSUUID.UUID.UUIDString);
        NSURL *dest=child(tmp,@"Local");
        Workspace *ws=[[Workspace alloc] initAt:dest.path];
        NSURL *example=[NSURL fileURLWithPath:@"work/Expedition" isDirectory:YES];
        NSError *error=nil;
        NSString *a=[OrchidImport copySelection:example toDocuments:dest error:&error];
        NSLog(@"SAMPLE_IMPORT %@ %@",a,error);
        demand([a isEqual:@"Import-01/Expedition.xcworkspace"]);
        demand([ws open:a] && ws.projects.count==2 && ws.isCollection);
        NSString *tool=[ws chooseProject:@"Import-01/Trails/TrailStats.xcodeproj"];
        demand(tool && [ws open:tool] && !ws.isCollection);
        demand([[[ws taskFor:@"" mode:@"run"] objectForKey:@"files"] count]==2);
        demand([ws open:a]);
        NSString *application=[ws chooseProject:@"Import-01/Orchard/Orchard.xcodeproj"];
        demand(application && [ws open:application] && ws.isNative);
        demand([ws nativeSources:@""].count==2);
        demand([ws.files containsObject:@"Import-01/Trails/Support/Distance.swift"]);
        demand(![fm fileExistsAtPath:child(dest,@"Import-01/Orchard/Orchard.xcodeproj/xcshareddata").path]);
        NSData *content=[@"print(42)\n" dataUsingEncoding:NSUTF8StringEncoding];
        NSURL *src=child(tmp,@"src");
        put(src,@"课程/main.swift",content);
        put(src,@"课程/.git/private.swift",content);
        put(src,@"课程/build/Generated.swift",content);
        put(src,@"课程/other.zip",content);
        NSString *b=[OrchidImport copySelection:src toDocuments:dest error:&error];
        NSLog(@"UNICODE_IMPORT %@ error=%@ code=%ld",b,error.localizedDescription,(long)error.code);
        demand([b isEqual:@"Import-02/课程/main.swift"]);
        demand([[ws open:b] isEqual:@"print(42)\n"]);
        demand(![fm fileExistsAtPath:child(dest,@"Import-02/课程/.git").path]);
        demand(![fm fileExistsAtPath:child(dest,@"Import-02/课程/build").path]);
        demand(![fm fileExistsAtPath:child(dest,@"Import-02/课程/other.zip").path]);
        NSURL *one=child(src,@"课程/main.swift");
        NSString *c=[OrchidImport copySelection:one toDocuments:dest error:&error];
        NSLog(@"SINGLE_IMPORT %@ error=%@ code=%ld",c,error.localizedDescription,(long)error.code);
        demand([c isEqual:@"Import-03/main.swift"] && [[ws open:c] isEqual:@"print(42)\n"]);
        demand([ws save:@"print(7)\n"] && [[NSData dataWithContentsOfURL:one] isEqual:content]);
        demand([[ws open:b] isEqual:@"print(42)\n"]);
        demand(invalid(child(src,@"课程/other.zip"),dest));
        demand(invalid(child(example,@"Expedition.xcworkspace"),dest));
        demand(invalid(dest,dest) && invalid(tmp,dest));
        NSURL *bad=child(tmp,@"bad"),*link=child(bad,@"link.swift");
        put(bad,@"a.swift",content);
        demand([fm createSymbolicLinkAtURL:link withDestinationURL:one error:NULL]);
        demand(invalid(bad,dest) && invalid(link,dest));
        NSURL *broken=child(tmp,@"broken");
        put(broken,@"a.swift",content);
        put(broken,@"b.swift",[NSData dataWithBytes:"\xff" length:1]);
        demand(invalid(broken,dest));
        put(tmp,@"zero.swift",[NSData dataWithBytes:"a\0b" length:3]);
        demand(invalid(child(tmp,@"zero.swift"),dest));
        put(tmp,@"huge.swift",[NSMutableData dataWithLength:262145]);
        demand(invalid(child(tmp,@"huge.swift"),dest));
        put(tmp,@"Deep/one/two/three/four/five/six/main.swift",content);
        demand(invalid(child(tmp,@"Deep"),dest));
        for (int i=0;i<301;i++) put(tmp,[NSString stringWithFormat:@"Many/f%d.swift",i],content);
        demand(invalid(child(tmp,@"Many"),dest));
        NSMutableData *chunk=[NSMutableData dataWithLength:262144];
        memset(chunk.mutableBytes,32,chunk.length);
        for (int i=0;i<33;i++) put(tmp,[NSString stringWithFormat:@"Huge/f%d.swift",i],chunk);
        demand(invalid(child(tmp,@"Huge"),dest));
        demand([fm removeItemAtURL:tmp error:NULL]);
        NSLog(@"IMPORT_COPY_PASS workspace, two build plans, unicode, isolation, ignored files, symlink, malformed data, depth and size limits");
    }
    return 0;
}
