#import "Project.h"
static NSString *str(id value) {return [value isKindOfClass:NSString.class]?value:nil;}
static NSArray *arr(id value) {return [value isKindOfClass:NSArray.class]?value:@[];}
static NSDictionary *dict(id value) {return [value isKindOfClass:NSDictionary.class]?value:@{};}
static NSDictionary *lookup(NSDictionary *pool,id ref) {return str(ref)?dict(pool[ref]):@{};}
static BOOL localPath(NSString *name) {
    if (!name || name.length>800 || [name hasPrefix:@"~"] || name.isAbsolutePath ||
        [name containsString:@"$"] || [name containsString:@"\\"] || [name containsString:@":"] ||
        [name rangeOfCharacterFromSet:NSCharacterSet.controlCharacterSet].location!=NSNotFound) return NO;
    for (NSString *part in name.pathComponents) if ([part hasPrefix:@"."]) return NO;
    return YES;
}
static NSString *resolveFile(NSString *ref,NSDictionary *pool,NSDictionary *parents) {
    NSMutableArray *parts=[NSMutableArray array];
    NSMutableSet *seen=[NSMutableSet set];
    for (int i=0;ref && i<16;i++) {
        if ([seen containsObject:ref]) return nil;
        [seen addObject:ref];
        NSDictionary *item=lookup(pool,ref);
        if (!(i==0?([item[@"isa"] isEqual:@"PBXFileReference"] || [item[@"isa"] isEqual:@"PBXFileSystemSynchronizedRootGroup"]):[item[@"isa"] isEqual:@"PBXGroup"])) return nil;
        NSString *tree=str(item[@"sourceTree"]);
        if (![tree isEqual:@"<group>"] && ![tree isEqual:@"SOURCE_ROOT"]) return nil;
        NSString *path=str(item[@"path"]);
        if (!path.length && i==0) return nil;
        if (path.length && ![path isEqual:@"."]) {
            if (!localPath(path)) return nil;
            [parts insertObject:path atIndex:0];
        }
        if ([tree isEqual:@"SOURCE_ROOT"]) {ref=nil;break;}
        if (parents[ref] && !str(parents[ref])) return nil;
        ref=str(parents[ref]);
    }
    if (ref || !parts.count) return nil;
    return [NSString pathWithComponents:parts];
}

// Resolve simple synchronized groups relative to a verified local project folder.
// Reject resource processing, build settings per file, symlinks and ambiguous input.
static NSArray *scanFolder(NSString *directory,NSString *relative,NSSet *exceptions,BOOL app) {
    if (!directory.length || !relative.length || !localPath(relative)) return nil;
    NSFileManager *manager=NSFileManager.defaultManager;
    NSString *folder=directory;
    for (NSString *name in relative.pathComponents) {
        folder=[folder stringByAppendingPathComponent:name];
        if (![[manager attributesOfItemAtPath:folder error:nil].fileType isEqual:NSFileTypeDirectory]) return nil;
    }
    NSMutableArray *members=[NSMutableArray array];
    NSMutableArray *queue=[NSMutableArray arrayWithObject:@""];
    NSUInteger count=0;
    while (queue.count) {
        NSString *prefix=queue.lastObject;
        [queue removeLastObject];
        NSString *absolute=prefix.length?[folder stringByAppendingPathComponent:prefix]:folder;
        NSArray *names=[manager contentsOfDirectoryAtPath:absolute error:nil];
        if (!names || names.count>300-count) return nil;
        count+=names.count;
        for (NSString *name in names) {
            if ([name hasPrefix:@"."]) continue;
            NSString *path=prefix.length?[prefix stringByAppendingPathComponent:name]:name;
            if (!localPath(path) || path.pathComponents.count>6) return nil;
            if ([exceptions containsObject:path]) continue;
            NSDictionary *a=[manager attributesOfItemAtPath:[folder stringByAppendingPathComponent:path] error:nil];
            if ([a.fileType isEqual:NSFileTypeDirectory]) {
                if (name.pathExtension.length) return nil;
                [queue addObject:path];
            } else if ([a.fileType isEqual:NSFileTypeRegular] &&
                       ([name.pathExtension isEqual:@"swift"] || (app && [@[@"m",@"c"] containsObject:name.pathExtension]))) {
                [members addObject:[relative stringByAppendingPathComponent:path]];
                if (members.count>12) return nil;
            } else return nil;
        }
    }
    return [members sortedArrayUsingSelector:@selector(compare:)];
}
@implementation OrchidProject
+ (instancetype)parse:(NSData *)data {return [self parse:data directory:nil];}
+ (instancetype)parse:(NSData *)data directory:(NSString *)directory {
    if (!data.length || data.length>1048576) return nil;
    NSDictionary *pl=dict([NSPropertyListSerialization propertyListWithData:data options:NSPropertyListImmutable format:NULL error:NULL]);
    NSDictionary *pool=dict(pl[@"objects"]);
    NSDictionary *root=lookup(pool,pl[@"rootObject"]);
    if (![root[@"isa"] isEqual:@"PBXProject"] || !pool.count || pool.count>12000) return nil;
    OrchidProject *result=[OrchidProject new];
    NSMutableDictionary *parents=[NSMutableDictionary dictionary];
    for (NSString *key in pool) {
        NSDictionary *entry=dict(pool[key]);
        if (![entry[@"isa"] isEqual:@"PBXGroup"]) continue;
        for (id child in arr(entry[@"children"])) if(str(child)) parents[child]=parents[child]?NSNull.null:key;
    }
    NSMutableArray *targets=[NSMutableArray array],*tools=[NSMutableArray array];
    for (id identifier in arr(root[@"targets"])) {
        NSDictionary *t=lookup(pool,identifier);
        NSString *name=str(t[@"name"]) ?: @"?";
        NSString *kind=str(t[@"productType"]) ?: str(t[@"isa"]) ?: @"?";
        NSString *shortKind=[kind stringByReplacingOccurrencesOfString:@"com.apple.product-type." withString:@""];
        [targets addObject:[NSString stringWithFormat:@"  %@   ·   %@",name,shortKind]];
        if ([t[@"isa"] isEqual:@"PBXNativeTarget"] && ([kind isEqual:@"com.apple.product-type.tool"] || [kind isEqual:@"com.apple.product-type.application"])) [tools addObject:t];
    }
    if (tools.count!=1) result.note=@"请选择仅含一个可执行目标的工程";
    NSDictionary *target=tools.count==1 ? tools.firstObject : @{};
    result.native=[target[@"productType"] isEqual:@"com.apple.product-type.application"];
    result.name=str(target[@"name"]);
    NSMutableArray *paths=[NSMutableArray array];
    if (arr(target[@"packageProductDependencies"]).count || arr(target[@"dependencies"]).count || arr(target[@"buildRules"]).count)
        result.note=@"暂不支持带依赖或构建规则的目标";
    NSArray *groups=arr(target[@"fileSystemSynchronizedGroups"]);
    if (groups.count>4) result.note=@"同步文件夹数量过多";
    for (id gid in groups) {
        if (result.note) break;
        NSDictionary *group=lookup(pool,gid);
        if (![group[@"isa"] isEqual:@"PBXFileSystemSynchronizedRootGroup"] ||
            dict(group[@"explicitFileTypes"]).count || arr(group[@"explicitFolders"]).count) {
            result.note=@"同步文件夹包含不支持的类型或目录设置";break;
        }
        NSMutableSet *skip=[NSMutableSet set];
        for (id eid in arr(group[@"exceptions"])) {
            NSDictionary *ex=lookup(pool,eid);
            if (![ex[@"isa"] isEqual:@"PBXFileSystemSynchronizedBuildFileExceptionSet"] ||
                lookup(pool,ex[@"target"])!=target || ![ex[@"membershipExceptions"] isKindOfClass:NSArray.class]) {
                result.note=@"暂不支持此类同步目录排除规则";break;
            }
            for (NSString *key in ex) {
                if (![@[@"isa",@"target",@"membershipExceptions"] containsObject:key]) result.note=@"暂不支持逐文件构建设置";
            }
            for (id p in arr(ex[@"membershipExceptions"])) {
                if (!localPath(str(p))) {result.note=@"同步目标的排除路径无效";break;}
                [skip addObject:p];
            }
        }
        if (result.note) break;
        NSString *path=resolveFile(str(gid),pool,parents);
        NSArray *files=scanFolder(directory,path,skip,result.native);
        if (!files) {result.note=@"请检查同步目录、文件数量或不支持的资源";break;}
        for (NSString *file in files) {
            if ([paths containsObject:file]) {result.note=@"同步源文件重复";break;}
            [paths addObject:file];
        }
    }
    NSUInteger sources=0;
    for (id ref in arr(target[@"buildPhases"])) {
        NSDictionary *phase=lookup(pool,ref);
        if (![phase[@"isa"] isEqual:@"PBXSourcesBuildPhase"]) {
            if (!([phase[@"isa"] isEqual:@"PBXFrameworksBuildPhase"] || [phase[@"isa"] isEqual:@"PBXResourcesBuildPhase"]) || arr(phase[@"files"]).count)
                result.note=@"暂不支持脚本、资源或额外链接阶段";
            continue;
        }
        sources++;
        for (id file in arr(phase[@"files"])) {
            NSDictionary *buildFile=lookup(pool,file);
            NSString *ref=str(buildFile[@"fileRef"]);
            NSString *path=[lookup(pool,ref)[@"isa"] isEqual:@"PBXFileReference"]?resolveFile(ref,pool,parents):nil;
            BOOL supported=[path.pathExtension isEqual:@"swift"] || (result.native && [@[@"m",@"c"] containsObject:path.pathExtension ?: @""]);
            if (!path || !supported || ![buildFile[@"isa"] isEqual:@"PBXBuildFile"] ||
                dict(buildFile[@"settings"]).count || buildFile[@"platformFilter"] || arr(buildFile[@"platformFilters"]).count) {
                result.note=@"路径、平台条件或源文件类型不受支持";continue;
            }
            if ([paths containsObject:path]) {result.note=@"工程源文件重复";continue;}
            [paths addObject:path];
        }
    }
    if (sources!=1 && !result.note) result.note=@"工程需要一个源文件构建阶段";
    if (paths.count>12 || (!paths.count && !result.note)) result.note=@"目标需要 1 至 12 个源文件";
    NSMutableArray *main=[NSMutableArray array];
    for (NSString *path in paths) if ([path.lastPathComponent isEqual:@"main.swift"]) [main addObject:path];
    if (!result.note && !result.native && main.count!=1) result.note=@"工程需要一个 main.swift 入口";
    if (result.native && !result.note) {
        NSMutableSet *seen=[NSMutableSet set];
        for (NSString *path in paths) {
            NSString *key=path.lastPathComponent.lowercaseString.precomposedStringWithCanonicalMapping;
            if ([seen containsObject:key]) result.note=@"同一目标的源文件请使用不同文件名";
            [seen addObject:key];
        }
        if (!result.name.length || [result.name rangeOfString:@"^[A-Za-z][A-Za-z0-9]{0,39}$" options:NSRegularExpressionSearch].length!=result.name.length)
            result.note=@"目标名限 1 至 40 个英文字母和数字，首字符为字母";
    }
    if (main.count==1) {
        [paths removeObject:main.firstObject];[paths insertObject:main.firstObject atIndex:0];
    }
    result.paths=paths;
    NSMutableString *info=[NSMutableString stringWithString:@"// Xcode 工程摘要  ·  只读\n\n目标\n"];
    [info appendString:[targets componentsJoinedByString:@"\n"]];
    if (groups.count) [info appendFormat:@"\n\n同步文件夹 · %lu",(unsigned long)groups.count];
    if (result.name) [info appendFormat:@"\n\n%@  ·  %lu 个源文件\n  %@",result.name,(unsigned long)paths.count,[paths componentsJoinedByString:@"\n  "]];
    if (result.native) {
        NSString *bid=[result.name isEqual:@"Orchard"]?@"org.localtest.orchidchild":[@"org.localtest.orchidchild." stringByAppendingString:result.name.lowercaseString?:@""];
        [info appendFormat:@"\n\n%@\n\nARM64 · iPadOS 17+ · Swift 6.3.2\nSwift、C、Objective-C · UIKit 接口有限。\n包名 %@\n",result.note ?: @"点「打包」导出已保存的工程。需另行签名。",bid];
    } else {
        [info appendFormat:@"\n\n%@\n\n按源文件清单编译，使用 WebAssembly 目标。\n",result.note ?: @"点「运行」编译已保存的工程文件。"];
    }
    [info appendString:@"不执行项目脚本，不采用 Xcode 构建设置。\n"];
    result.overview=info;
    return result;
}
@end
