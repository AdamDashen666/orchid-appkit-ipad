#import "Import.h"
#import <fcntl.h>
#import <sys/stat.h>
#import <unistd.h>
#import <errno.h>
#import <string.h>
static NSString *failImport(NSError **error,NSString *reason) {
    if (error) *error=[NSError errorWithDomain:@"OrchidImport" code:1 userInfo:@{NSLocalizedDescriptionKey:reason}];
    return nil;
}
static BOOL pathBelow(NSString *p,NSString *base) {
    return [p isEqual:base] || [p hasPrefix:[base stringByAppendingString:@"/"]];
}
static BOOL isManifest(NSString *path,NSString *type,NSString *name) {
    return [path.lastPathComponent isEqual:name] && [path.stringByDeletingLastPathComponent.pathExtension.lowercaseString isEqual:type];
}
static BOOL leaf(NSString *file) {
    return [@[@"swift",@"txt",@"md",@"h",@"c",@"m",@"cpp",@"json",@"py",@"js"] containsObject:file.pathExtension.lowercaseString];
}
// Open relative to a directory descriptor. For user-selected folders, refuse
// symlinks at every component, including when a provider replaces a file.
static NSData *readLocal(int root,NSArray<NSString *> *path,NSUInteger limit) {
    int current=dup(root);
    if (current<0) return nil;
    for (NSUInteger i=0;i<path.count;i++) {
        BOOL last=i+1==path.count;
        NSString *name=path[i];
        if (!name.length || [name isEqual:@"."] || [name isEqual:@".."] || [name containsString:@"/"]) {close(current);return nil;}
        int next=openat(current,name.fileSystemRepresentation,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK|(last?0:O_DIRECTORY));
        close(current);
        if (next<0) return nil;
        current=next;
    }
    struct stat info={0};
    if (fstat(current,&info) || !S_ISREG(info.st_mode) || info.st_size<0 || (uint64_t)info.st_size>limit) {close(current);return nil;}
    NSMutableData *data=[NSMutableData dataWithLength:(NSUInteger)info.st_size];
    NSUInteger offset=0;
    while (offset<data.length) {
        ssize_t n=read(current,(char *)data.mutableBytes+offset,data.length-offset);
        if (n<0 && errno==EINTR) continue;
        if (n<=0) {close(current);return nil;}
        offset+=n;
    }
    char byte;
    BOOL ended=read(current,&byte,1)==0;
    close(current);
    return ended?data:nil;
}
@implementation OrchidImport
+ (NSString *)copySelection:(NSURL *)url toDocuments:(NSURL *)documents error:(NSError **)error {
    if (!url.isFileURL || !documents.isFileURL || !url.path.length || [url.path isEqual:@"/"])
        return failImport(error,@"请选择源码或工程所在的文件夹");
    NSFileManager *fm=NSFileManager.defaultManager;
    NSDictionary *attrs=[fm attributesOfItemAtPath:url.path error:nil];
    BOOL directory=[attrs.fileType isEqual:NSFileTypeDirectory];
    if (!directory && ![attrs.fileType isEqual:NSFileTypeRegular]) return failImport(error,@"无法读取或选择了符号链接");
    if ([url.lastPathComponent hasPrefix:@"."] || [@[@"xcodeproj",@"xcworkspace"] containsObject:url.pathExtension.lowercaseString])
        return failImport(error,@"请选择工程包上一级目录，保留相对路径");
    NSString *root=documents.URLByResolvingSymlinksInPath.path;
    NSString *source=url.URLByResolvingSymlinksInPath.path;
    // Apple file URL APIs can represent the temporary volume as either
    // /var or /private/var. Compare normalized file paths in one namespace.
    NSString *resolvedRoot=root.stringByResolvingSymlinksInPath;
    NSString *resolvedSource=source.stringByResolvingSymlinksInPath;
    if (![root isAbsolutePath] || ![source isAbsolutePath] || ![[fm attributesOfItemAtPath:root error:nil].fileType isEqual:NSFileTypeDirectory])
        return failImport(error,@"文稿目录不可用");
    if ([resolvedSource isEqual:resolvedRoot] || (directory && pathBelow(resolvedRoot,resolvedSource))) return failImport(error,@"请勿导入包含本机文稿根目录的文件夹");
    if (!directory && !leaf(source)) return failImport(error,@"所选文件类型不受支持");
    NSMutableArray *paths=[NSMutableArray array];
    if (directory) {
        __block BOOL readFailure=NO;
        NSURL *parent=[NSURL fileURLWithPath:source isDirectory:YES];
        NSDirectoryEnumerator *en=[fm enumeratorAtURL:parent includingPropertiesForKeys:nil options:NSDirectoryEnumerationSkipsHiddenFiles
            errorHandler:^BOOL(NSURL *file,NSError *e){readFailure=YES;return NO;}];
        NSUInteger visited=0;
        for (NSURL *file in en) {
            if (++visited>2500) return failImport(error,@"超过 2500 个目录项");
            NSUInteger level=en.level;
            NSArray *pieces=file.path.pathComponents;
            if (!level || level>=pieces.count)
                return failImport(error,@"文件夹层级异常");
            NSString *base=[NSString pathWithComponents:[pieces subarrayWithRange:NSMakeRange(0,pieces.count-level)]];
            if (![base.stringByResolvingSymlinksInPath isEqual:resolvedSource])
                return failImport(error,@"文件提供方返回了不同的根目录");
            NSString *relative=[NSString pathWithComponents:[pieces subarrayWithRange:NSMakeRange(pieces.count-level,level)]];
            NSString *last=relative.lastPathComponent;
            NSDictionary *item=[fm attributesOfItemAtPath:file.path error:nil];
            if (!item || [item.fileType isEqual:NSFileTypeSymbolicLink]) return failImport(error,@"导入取消，目录包含链接或不可读文件");
            if ([item.fileType isEqual:NSFileTypeDirectory]) {
                if ([@[@"build",@"DerivedData",@"xcuserdata",@"node_modules",@"Pods"] containsObject:last] ||
                    [@[@"app",@"framework",@"bundle",@"xcassets",@"xcframework",@"appex",@"dSYM"] containsObject:last.pathExtension]) [en skipDescendants];
                continue;
            }
            BOOL manifest=isManifest(relative,@"xcodeproj",@"project.pbxproj") || isManifest(relative,@"xcworkspace",@"contents.xcworkspacedata");
            if (!leaf(relative) && !manifest) continue;
            if (![item.fileType isEqual:NSFileTypeRegular] || relative.pathComponents.count>(manifest?7:6)) return failImport(error,@"目录层级过深或不是普通文件");
            [paths addObject:relative];
            if (paths.count>300) return failImport(error,@"最多导入 300 个文件");
        }
        if (readFailure || !en) return failImport(error,@"提供方未能读取整个目录");
    } else [paths addObject:source.lastPathComponent];
    if (!paths.count) return failImport(error,@"所选内容中没有支持的源码或工程");
    NSMutableSet *unique=[NSMutableSet set];
    for (NSString *p in paths) {
        NSString *key=p.precomposedStringWithCanonicalMapping.lowercaseString;
        if ([unique containsObject:key] || [p containsString:@"\\"] || [p containsString:@":"] ||
            [p rangeOfCharacterFromSet:NSCharacterSet.controlCharacterSet].location!=NSNotFound)
            return failImport(error,@"不支持重名或特殊路径");
        [unique addObject:key];
    }
    NSString *stage=[root stringByAppendingPathComponent:[@".orchid-import-" stringByAppendingString:NSUUID.UUID.UUIDString]];
    if (![fm createDirectoryAtPath:stage withIntermediateDirectories:NO attributes:nil error:error]) return nil;
    int fd=-1;
    BOOL committed=NO;
    @try {
        fd=open(source.fileSystemRepresentation,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK|(directory?O_DIRECTORY:0));
        if (fd<0) return failImport(error,@"无法读取所选目录");
        NSString *first=nil;
        NSInteger best=999;
        NSUInteger total=0;
        for (NSString *path in [paths sortedArrayUsingSelector:@selector(localizedStandardCompare:)]) {
            BOOL project=isManifest(path,@"xcodeproj",@"project.pbxproj");
            BOOL workspace=isManifest(path,@"xcworkspace",@"contents.xcworkspacedata");
            NSUInteger cap=workspace?131072:(project?1048576:262144);
            NSData *data=readLocal(fd,directory?path.pathComponents:@[],cap);
            if (!data || ![[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding] ||
                (data.length && memchr(data.bytes,0,data.length))) return failImport(error,@"文件超限、不是 UTF-8 或读取时发生变化");
            total+=data.length;
            if (total>8388608) return failImport(error,@"导入总计不得超过 8 MiB");
            NSString *out=[stage stringByAppendingPathComponent:path];
            if (![fm createDirectoryAtPath:out.stringByDeletingLastPathComponent withIntermediateDirectories:YES attributes:nil error:error] ||
                ![data writeToFile:out options:NSDataWritingWithoutOverwriting error:error]) return nil;
            NSString *candidate=project||workspace?path.stringByDeletingLastPathComponent:path;
            // Prefer a top-level project over its auto-generated internal workspace.
            BOOL inner=NO;
            for (NSString *part in candidate.stringByDeletingLastPathComponent.pathComponents)
                if ([@[@"xcodeproj",@"xcworkspace"] containsObject:part.pathExtension.lowercaseString]) inner=YES;
            NSInteger rank=(workspace?0:project?10:[path.lastPathComponent isEqual:@"main.swift"]?20:30)+candidate.pathComponents.count;
            if (!inner && rank<best) {best=rank;first=candidate;}
        }
        if (!first) return failImport(error,@"缺少可打开的源码或工程");
        for (int index=1;index<=999;index++) {
            NSString *name=[NSString stringWithFormat:@"Import-%02d",index];
            NSString *target=[root stringByAppendingPathComponent:name];
            if ([fm fileExistsAtPath:target]) continue;
            if (![fm moveItemAtPath:stage toPath:target error:error]) return nil;
            committed=YES;
            return [name stringByAppendingPathComponent:first];
        }
        return failImport(error,@"导入目录数量已达上限");
    } @finally {
        if (fd>=0) close(fd);
        if (!committed) [fm removeItemAtPath:stage error:nil];
    }
}
@end
