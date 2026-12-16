#import "Workspace.h"
#import "Collection.h"
#define collectionCheck(test) do { if (!(test)) { NSLog(@"WORKSPACE_FAILURE line %d %@",__LINE__,s.failure);return 1; } } while (0)
static NSData *xml(NSString *elements) {
    return [[NSString stringWithFormat:@"<Workspace version=\"1.0\">%@</Workspace>",elements] dataUsingEncoding:NSUTF8StringEncoding];
}
int main(void) {
    @autoreleasepool {
        NSFileManager *fm=NSFileManager.defaultManager;
        NSString *dir=[NSTemporaryDirectory() stringByAppendingPathComponent:NSUUID.UUID.UUIDString];
        Workspace *s=[[Workspace alloc] initAt:dir];
        NSString *dest=[dir stringByAppendingPathComponent:@"Area"];
        collectionCheck([fm copyItemAtPath:@"work/Expedition" toPath:dest error:NULL]);
        NSString *bundle=@"Area/Expedition.xcworkspace";
        collectionCheck([s.files containsObject:bundle]);
        NSString *summary=[s open:bundle];
        collectionCheck([summary containsString:@"2 个工程"] && [summary containsString:@"Support/Distance.swift"] && [summary containsString:@"Window.m"]);
        collectionCheck(![summary containsString:@"Excluded.swift"]);
        collectionCheck(s.isCollection && s.isProject && !s.isNative && s.projects.count==2);
        collectionCheck(![s save:@"Not writable"] && ![s taskFor:summary mode:@"run"] && ![s nativeSources:summary]);
        NSString *first=s.projects.firstObject,*second=s.projects.lastObject;
        collectionCheck([first isEqual:@"Area/Trails/TrailStats.xcodeproj"] && [second isEqual:@"Area/Orchard/Orchard.xcodeproj"]);
        collectionCheck(![s chooseProject:@"other.xcodeproj"]);
        NSString *tool=[s open:[s chooseProject:first]];
        collectionCheck(!s.isCollection && s.isProject && !s.isNative && !s.projects.count);
        collectionCheck([[s taskFor:tool mode:@"run"][@"files"] count]==2);
        collectionCheck([[s open:s.lastCollection] isEqual:summary]);
        NSString *app=[s open:[s chooseProject:second]];
        collectionCheck(s.isNative && [s nativeSources:app].count==2);
        collectionCheck([[s open:s.lastCollection] isEqual:summary] && !s.isNative && !s.nativeBaseline);
        NSData *initial=s.baseline;
        NSString *metadata=[[dir stringByAppendingPathComponent:bundle] stringByAppendingPathComponent:@"contents.xcworkspacedata"];
        collectionCheck([xml(@"<FileRef location='group:Missing.xcodeproj'/>") writeToFile:metadata atomically:YES]);
        collectionCheck(![s chooseProject:first] && ![s open:bundle] && [s.path isEqual:bundle]);
        collectionCheck([initial writeToFile:metadata atomically:YES]);
        NSString *file=[[dir stringByAppendingPathComponent:first] stringByAppendingPathComponent:@"project.pbxproj"];
        collectionCheck([@"changed" writeToFile:file atomically:YES encoding:NSUTF8StringEncoding error:NULL]);
        collectionCheck(![s chooseProject:first] && ![s open:bundle]);
        collectionCheck([fm createSymbolicLinkAtPath:[dest stringByAppendingPathComponent:@"Alias.xcodeproj"] withDestinationPath:[dir stringByAppendingPathComponent:second] error:NULL]);
        collectionCheck([xml(@"<FileRef location='group:Alias.xcodeproj'/>") writeToFile:metadata atomically:YES]);
        collectionCheck(![s open:bundle]);
        for (NSString *loc in @[@"group:../bad.xcodeproj",@"group:/etc/X.xcodeproj",@"group:$VAR.xcodeproj",@"group:~user/A.xcodeproj",@"absolute:/Test.xcodeproj",
                                  @"group:foo//Test.xcodeproj",@"group:foo%2FTest.xcodeproj",@"container:src/.tmp/Test.xcodeproj",@"group:Test.xcworkspace",
                                  @"group:Test.xcodeproj/../Test.xcodeproj",@"group:Test.xcodeproj\\Foo.xcodeproj",@"group:./Test.xcodeproj"]) {
            NSString *row=[NSString stringWithFormat:@"<FileRef location='%@'/>",loc];
            collectionCheck(![OrchidCollection projects:xml(row)]);
        }
        NSData *good=xml(@"<Group name='团队' location='group:团队'><FileRef location='group:茶 &amp; 水.xcodeproj'/><FileRef location='container:One.xcodeproj'/></Group>");
        NSArray *expected=@[@"团队/茶 & 水.xcodeproj",@"One.xcodeproj"];
        collectionCheck([[OrchidCollection projects:good] isEqual:expected]);
        collectionCheck(![OrchidCollection projects:xml(@"<FileRef location='group:One.xcodeproj'/><FileRef location='container:ONE.xcodeproj'/>")]);
        collectionCheck(![OrchidCollection projects:[@"<!DOCTYPE Workspace [<!ENTITY a 'input'>]><Workspace version='1.0'><FileRef location='group:&a;.xcodeproj'/></Workspace>" dataUsingEncoding:NSUTF8StringEncoding]]);
        collectionCheck(![OrchidCollection projects:xml(@"<FileRef location='group:One.xcodeproj'><FileRef location='group:Two.xcodeproj'/></FileRef>")]);
        collectionCheck(![OrchidCollection projects:xml(@"<Unknown/><FileRef location='group:One.xcodeproj'/>")]);
        collectionCheck(![OrchidCollection projects:[NSMutableData dataWithLength:131073]]);
        NSMutableString *many=[NSMutableString string];
        for (int i=0;i<16;i++) [many appendFormat:@"<FileRef location='group:P%d.xcodeproj'/>",i];
        collectionCheck([OrchidCollection projects:xml(many)].count==16);
        [many appendString:@"<FileRef location='group:Overflow.xcodeproj'/>"];
        collectionCheck(![OrchidCollection projects:xml(many)]);
        NSLog(@"ORCHID_WORKSPACE_READER_PASS group container Unicode target membership read-only stale XML edited project symlink duplicate limits");
        return 0;
    }
}
