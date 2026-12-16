#import "Workspace.h"
#import "Project.h"
#import "Collection.h"
static const NSUInteger limit=256*1024;
static BOOL allowed(NSString *name) {
    return [@[@"swift",@"txt",@"md",@"h",@"c",@"m",@"cpp",@"json",@"py",@"js"] containsObject:name.pathExtension.lowercaseString];
}
@implementation Workspace
- (instancetype)initAt:(NSString *)root {
    if ((self=[super init])) {
        _root=root.copy;
        NSError *error=nil;
        if (![NSFileManager.defaultManager createDirectoryAtPath:root withIntermediateDirectories:YES attributes:nil error:&error]) {
            _failure=error.localizedDescription;
            return self;
        }
        NSString *example=@"// Swift 6.3.3 · Standard library\n// A small Swift workspace\nstruct Trail {\n    let name: String\n    let distance: Double\n\n    func summary() -> String {\n        \"\\(name) · \\(distance) km\"\n    }\n}\n\nlet routes = [\n    Trail(name: \"Cedar Ridge\", distance: 4.2),\n    Trail(name: \"Silver Lake\", distance: 7.8)\n]\n\nfor route in routes {\n    print(route.summary())\n}\n";
        if (![NSFileManager.defaultManager contentsOfDirectoryAtPath:root error:nil].count) {
            [@{@"Trails.swift":example,@"Check.swift":@"import Testing\n\n// 工具 → 运行测试\n@Test func total() {\n    #expect([3, 5, 8].reduce(0, +) == 16)\n}\n",
              @"JSON.swift":@"import Foundation\n\nlet data = Data(\"[3,5,8]\".utf8)\nlet values = try JSONDecoder().decode([Int].self, from: data)\nprint(values.reduce(0, +))\n",
              @"Notes.md":@"# Orchid\n\n点「运行」在本机编译并运行 Swift 程序。目标为 WebAssembly，包含 WASI 版 Foundation。暂不支持 UIKit 或 SwiftUI。\n「工具」中的运行测试支持 Swift Testing。光标停在符号上可用快速帮助、定义、引用等操作。\n「语法」仅解析。「类型」会检查类型，不会运行。\n多文件示例在 Sample/main.swift。同一子目录中的其他 .swift 文件会一并编译，stdin.txt 作为标准输入。请先保存其他文件，在主文件中运行。\n点「打开」导入单个 UTF-8 文件或工程文件夹。只编辑独立副本。也可将文件放到本机目录后点刷新。\n"} enumerateKeysAndObjectsUsingBlock:^(NSString *name, NSString *value, BOOL *stop) {
                [[value dataUsingEncoding:NSUTF8StringEncoding] writeToFile:[root stringByAppendingPathComponent:name] options:NSDataWritingWithoutOverwriting error:nil];
            }];
            NSString *template=[NSBundle.mainBundle.resourcePath stringByAppendingPathComponent:@"Template"];
            if ([NSFileManager.defaultManager fileExistsAtPath:template]) {
                [NSFileManager.defaultManager copyItemAtPath:template toPath:[root stringByAppendingPathComponent:@"TrailStats"] error:nil];
            }
            NSString *sample=[root stringByAppendingPathComponent:@"Sample"];
            if ([NSFileManager.defaultManager createDirectoryAtPath:sample withIntermediateDirectories:NO attributes:nil error:nil]) {
                NSDictionary *examples=@{@"main.swift":@"showSquare(Int(readLine() ?? \"\") ?? 0)\n\n// 工具 → 跳到定义，可打开 Math.swift\n// 输入来自同目录的 stdin.txt\n",
                @"Math.swift":@"func showSquare(_ input: Int) {\n    print(\"Square: \\(square(input))\")\n}\n\nfunc square<T: Numeric>(_ value: T) -> T {\n    value * value\n}\n",@"stdin.txt":@"9\n"};
                for (NSString *file in examples) {
                    [[examples[file] dataUsingEncoding:NSUTF8StringEncoding] writeToFile:[sample stringByAppendingPathComponent:file] options:NSDataWritingWithoutOverwriting error:nil];
                }
            }
        }
    }
    return self;
}
- (NSArray *)files {
    NSMutableArray *list=[NSMutableArray array];
    NSFileManager *fm=NSFileManager.defaultManager;
    NSDirectoryEnumerator *en=[fm enumeratorAtPath:self.root];
    for (NSString *name in en) {
        if (list.count>=300) break;
        NSDictionary *a=en.fileAttributes;
        BOOL hidden=[name.lastPathComponent hasPrefix:@"."];
        if ([a.fileType isEqual:NSFileTypeDirectory]) {
            if (!hidden && [@[@"xcodeproj",@"xcworkspace"] containsObject:name.pathExtension.lowercaseString]) {
                [list addObject:name];[en skipDescendants];
            } else if (hidden || name.pathComponents.count>=7 || [@[@"DerivedData",@"build",@"xcuserdata"] containsObject:name.lastPathComponent]) [en skipDescendants];
        } else if (!hidden && [a.fileType isEqual:NSFileTypeRegular] && allowed(name)) [list addObject:name];
    }
    return [list sortedArrayUsingSelector:@selector(localizedStandardCompare:)];
}
- (NSData *)read:(NSString *)name {
    self.failure=@"文件不可用，请刷新";
    BOOL project=[name.lastPathComponent isEqual:@"project.pbxproj"] && [name.stringByDeletingLastPathComponent.pathExtension.lowercaseString isEqual:@"xcodeproj"];
    BOOL collection=[name.lastPathComponent isEqual:@"contents.xcworkspacedata"] && [name.stringByDeletingLastPathComponent.pathExtension.lowercaseString isEqual:@"xcworkspace"];
    NSUInteger maximum=collection?131072:(project?1048576:limit);
    if (!name.length || name.isAbsolutePath || [name.pathComponents containsObject:@".."] || (!collection && !project && !allowed(name))) return nil;
    NSString *p=self.root;
    for (NSString *part in name.pathComponents) {
        p=[p stringByAppendingPathComponent:part];
        NSDictionary *a=[NSFileManager.defaultManager attributesOfItemAtPath:p error:nil];
        if (!a || [a.fileType isEqual:NSFileTypeSymbolicLink]) return nil;
    }
    NSDictionary *a=[NSFileManager.defaultManager attributesOfItemAtPath:p error:nil];
    if (![a.fileType isEqual:NSFileTypeRegular]) return nil;
    self.failure=collection?@"工作区清单超过 128 KiB":(project?@"工程文件超过 1 MiB":@"文件超过 256 KB");
    if (a.fileSize>maximum) return nil;
    NSError *error=nil;
    NSData *data=[NSData dataWithContentsOfFile:p options:0 error:&error];
    if (!data) self.failure=error.localizedDescription;
    else if (data.length<=maximum) { self.failure=nil; return data; }
    return nil;
}
- (BOOL)isCollection {return [self.path.pathExtension.lowercaseString isEqual:@"xcworkspace"];}
- (BOOL)isProject {return self.isCollection || [self.path.pathExtension.lowercaseString isEqual:@"xcodeproj"];}
- (BOOL)isNative { return self.nativeManifest.length!=0; }
- (OrchidProject *)parseProject:(NSData *)data path:(NSString *)path {
    NSString *folder=path.stringByDeletingLastPathComponent;
    return [OrchidProject parse:data directory:folder.length?[self.root stringByAppendingPathComponent:folder]:self.root];
}
- (void)findTarget {
    self.nativeManifest=nil;
    self.nativeProduct=nil;
    self.nativeBaseline=nil;
    self.memberPaths=nil;
    self.projects=nil;
    self.projectMetadata=nil;
    if (self.isCollection) return;
    if (self.isProject) {
        OrchidProject *project=[self parseProject:self.baseline path:self.path];
        self.memberPaths=project.paths;
        if (project.native) {
            self.nativeManifest=self.path;
            self.nativeProduct=project.name;
            self.nativeBaseline=self.baseline;
        }
        return;
    }
    if (![@[@"swift",@"m",@"c"] containsObject:self.path.pathExtension]) return;
    // Do not silently choose between two targets that include the same path.
    NSString *folder=self.path.stringByDeletingLastPathComponent;
    NSUInteger inspected=0;
    for (NSUInteger depth=0;depth<=7;depth++) {
        NSString *base=folder.length?[self.root stringByAppendingPathComponent:folder]:self.root;
        NSArray *entries=[NSFileManager.defaultManager contentsOfDirectoryAtPath:base error:nil];
        for (NSString *entry in entries) {
            if ([entry hasPrefix:@"."] || ![entry.pathExtension.lowercaseString isEqual:@"xcodeproj"]) continue;
            if (++inspected>8) { self.nativeManifest=nil;self.nativeProduct=nil;self.nativeBaseline=nil;self.failure=nil;return; }
            NSString *manifest=folder.length?[folder stringByAppendingPathComponent:entry]:entry;
            NSData *data=[self read:[manifest stringByAppendingPathComponent:@"project.pbxproj"]];
            self.failure=nil;
            OrchidProject *target=[self parseProject:data path:manifest];
            if (!target.native) continue;
            NSString *part=folder.length?[self.path substringFromIndex:folder.length+1]:self.path;
            if (![target.paths containsObject:part]) continue;
            if (self.nativeManifest) {self.nativeManifest=nil;self.nativeProduct=nil;self.nativeBaseline=nil;return;}
            self.nativeManifest=manifest;
            self.nativeProduct=target.name;
            self.nativeBaseline=data;
            self.memberPaths=target.paths;
        }
        if (!folder.length) break;
        folder=folder.stringByDeletingLastPathComponent;
    }
}
- (NSString *)nativeExample {return [self example:@"Orchard" directory:@"Examples" first:@"Score.swift"];}
- (NSString *)workspaceExample {
    return [self copySample:@"Expedition" directory:@"Expedition" first:@"Expedition.xcworkspace"];
}
- (NSString *)pulseExample {return [self example:@"Pulse" directory:@"Pulse" first:@"Sources/Water.swift"];}
- (NSString *)example:(NSString *)name directory:(NSString *)source first:(NSString *)first {
    return [self copySample:name directory:[@"Native" stringByAppendingPathComponent:source] first:first];
}
- (NSString *)copySample:(NSString *)name directory:(NSString *)source first:(NSString *)first {
    NSString *template=[NSBundle.mainBundle.resourcePath stringByAppendingPathComponent:source];
    NSFileManager *fm=NSFileManager.defaultManager;
    for (int i=1;i<=999;i++) {
        NSString *folder=[NSString stringWithFormat:@"%@-%02d",name,i];
        NSString *dest=[self.root stringByAppendingPathComponent:folder];
        if ([fm fileExistsAtPath:dest]) continue;
        NSError *error=nil;
        if (![fm copyItemAtPath:template toPath:dest error:&error]) { self.failure=error.localizedDescription;return nil; }
        self.failure=nil;return [folder stringByAppendingPathComponent:first];
    }
    self.failure=@"请先整理示例工程";return nil;
}
- (NSDictionary *)nativeSources:(NSString *)current {
    if (!self.isNative) { self.failure=@"请打开原生示例";return nil; }
    NSString *manifest=self.nativeManifest;
    NSString *folder=manifest.stringByDeletingLastPathComponent;
    NSData *metadata=[self read:[manifest stringByAppendingPathComponent:@"project.pbxproj"]];
    if (!metadata || ![self.nativeBaseline isEqual:metadata]) {
        self.failure=@"工程清单缺失或已变动，请刷新";return nil;
    }
    OrchidProject *project=[self parseProject:metadata path:manifest];
    if (!project.native || project.note) {self.failure=project.note ?: @"需要原生应用目标";return nil;}
    if (![self.memberPaths isEqual:project.paths]) {self.failure=@"源文件清单已变动，请刷新";return nil;}
    NSMutableDictionary *sources=[NSMutableDictionary dictionary];
    NSUInteger total=0;
    for (NSString *part in project.paths) {
        NSString *path=folder.length?[folder stringByAppendingPathComponent:part]:part;
        NSData *data=[self read:path];
        if (!data) return nil;
        NSString *text=[[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
        if ([path isEqual:self.path]) {
            if (![self.baseline isEqual:data]) {self.failure=@"原文件已变动，请刷新或存副本";return nil;}
            text=current;
        }
        if (!text.length || [text rangeOfString:[NSString stringWithFormat:@"%C",(unichar)0]].location!=NSNotFound) {
            self.failure=@"源文件必须是非空 UTF-8 文本";return nil;
        }
        total+=[text lengthOfBytesUsingEncoding:NSUTF8StringEncoding];
        if (total>131072) {self.failure=@"原生源文件总计最多 128 KiB";return nil;}
        sources[part]=text;
    }
    self.failure=nil;
    return sources;
}
- (NSString *)openCollection:(NSString *)name {
    NSData *data=[self read:[name stringByAppendingPathComponent:@"contents.xcworkspacedata"]];
    if (!data) return nil;
    NSArray *members=[OrchidCollection projects:data];
    if (!members) {self.failure=@"仅支持最多 16 个本地工程的工作区，请检查路径和格式";return nil;}
    NSString *folder=name.stringByDeletingLastPathComponent;
    NSMutableArray *paths=[NSMutableArray array];
    NSMutableDictionary *baselines=[NSMutableDictionary dictionary];
    NSMutableString *info=[NSMutableString stringWithFormat:@"// Xcode 工作区  ·  只读\n\n%lu 个工程\n",(unsigned long)members.count];
    NSUInteger total=0;
    for (NSString *relative in members) {
        NSString *path=folder.length?[folder stringByAppendingPathComponent:relative]:relative;
        NSData *meta=[self read:[path stringByAppendingPathComponent:@"project.pbxproj"]];
        if (!meta) {self.failure=[@"无法读取工程 " stringByAppendingString:relative];return nil;}
        total+=meta.length;
        if (total>4194304) {self.failure=@"工作区内工程清单总计最多 4 MiB";return nil;}
        OrchidProject *member=[self parseProject:meta path:path];
        if (!member) {self.failure=[@"无效的工程 " stringByAppendingString:relative];return nil;}
        [paths addObject:path];
        baselines[path]=meta;
        [info appendFormat:@"\n%lu. %@\n   %@  ·  %@\n",(unsigned long)paths.count,relative,member.name ?: @"未选择目标",
            member.note ?: (member.native?@"iPadOS · 导出 IPA":@"WASI · 本地运行")];
        if (!member.note) for (NSString *source in member.paths) [info appendFormat:@"   %@\n",source];
    }
    [info appendString:@"\n点「选工程」切换到成员，再运行或打包。\n「工具」中的「返回工作区」可切换项目。\n仅按单个目标读取源文件，不执行跨工程构建、脚本或方案。\n"];
    self.path=name;self.baseline=data;
    [self findTarget];
    self.projects=paths;
    self.lastCollection=name;
    self.projectMetadata=baselines;
    self.failure=nil;
    return info;
}
- (NSString *)chooseProject:(NSString *)path {
    if (!self.isCollection || ![self.projects containsObject:path]) {self.failure=@"请选择工作区中的工程";return nil;}
    NSData *xml=[self read:[self.path stringByAppendingPathComponent:@"contents.xcworkspacedata"]];
    if (![self.baseline isEqual:xml]) { self.failure=@"工作区已变动，请刷新";return nil; }
    NSData *pbx=[self read:[path stringByAppendingPathComponent:@"project.pbxproj"]];
    if (![self.projectMetadata[path] isEqual:pbx]) { self.failure=@"成员工程已变动，请刷新";return nil; }
    self.failure=nil;
    return path;
}
- (NSString *)open:(NSString *)name {
    if ([name.pathExtension.lowercaseString isEqual:@"xcworkspace"]) return [self openCollection:name];
    if ([name.pathExtension.lowercaseString isEqual:@"xcodeproj"]) {
        NSData *data=[self read:[name stringByAppendingPathComponent:@"project.pbxproj"]];
        if (!data) return nil;
        OrchidProject *project=[self parseProject:data path:name];
        if (!project) {self.failure=@"无法读取 Xcode 工程";return nil;}
        self.path=name;self.baseline=data;[self findTarget];
        return project.overview;
    }
    if (!allowed(name)) {self.failure=@"不支持的文件类型";return nil;}
    NSData *data=[self read:name];
    if (!data) return nil;
    NSString *text=[[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
    if (!text || [data rangeOfData:[NSData dataWithBytes:"\0" length:1] options:0 range:NSMakeRange(0,data.length)].location!=NSNotFound) {
        self.failure=@"仅支持 UTF-8 文本"; return nil;
    }
    self.path=name;
    self.baseline=data;
    [self findTarget];
    return text;
}
+ (NSArray *)nativeDiagnostics:(NSString *)log sources:(NSDictionary *)source {
    NSRegularExpression *re=[NSRegularExpression regularExpressionWithPattern:@"^\\./(.+?):([0-9]+):([0-9]+): (?:fatal )?error:" options:NSRegularExpressionAnchorsMatchLines error:nil];
    NSMutableArray *items=[NSMutableArray array];
    for (NSTextCheckingResult *match in [re matchesInString:log options:0 range:NSMakeRange(0,log.length)]) {
        NSString *path=[log substringWithRange:[match rangeAtIndex:1]];
        NSString *text=source[path];
        if (!text) continue;
        NSInteger row=[log substringWithRange:[match rangeAtIndex:2]].integerValue;
        NSInteger column=[log substringWithRange:[match rangeAtIndex:3]].integerValue;
        if (row<1 || column<1) continue;
        NSUInteger start=0;
        for (NSInteger i=1;i<row;i++) {
            NSRange next=[text rangeOfString:@"\n" options:0 range:NSMakeRange(start,text.length-start)];
            if (next.location==NSNotFound) {start=NSNotFound;break;}
            start=NSMaxRange(next);
        }
        if (start==NSNotFound) continue;
        // Compiler columns count UTF-8 bytes. TextKit ranges count UTF-16 code units.
        NSRange line=[text lineRangeForRange:NSMakeRange(start,0)];
        NSData *encoded=[[text substringWithRange:line] dataUsingEncoding:NSUTF8StringEncoding];
        if ((NSUInteger)(column-1)>encoded.length) continue;
        NSString *prefix=[[NSString alloc] initWithBytes:encoded.bytes length:column-1 encoding:NSUTF8StringEncoding];
        if (!prefix) continue;
        NSUInteger offset=start+prefix.length;
        if (offset>text.length) continue;
        [items addObject:@{@"file":path,@"title":[NSString stringWithFormat:@"%@:%ld:%ld",path,(long)row,(long)column],
                           @"line":@(row),@"start":@(offset),@"length":@0}];
        if (items.count>=20) break;
    }
    return items;
}
- (NSString *)create:(NSString *)source {
    NSData *data=[source dataUsingEncoding:NSUTF8StringEncoding];
    if (!data || data.length>limit) { self.failure=@"请将文件限制在 256 KB 内"; return nil; }
    for (int i=1;i<=999;i++) {
        NSString *name=[NSString stringWithFormat:@"Draft-%02d.%@",i,source.length && self.path.pathExtension.length ? (self.isProject?@"txt":self.path.pathExtension) : @"swift"];
        NSString *path=[self.root stringByAppendingPathComponent:name];
        if ([NSFileManager.defaultManager fileExistsAtPath:path]) continue;
        NSError *error=nil;
        if (![data writeToFile:path options:NSDataWritingWithoutOverwriting error:&error]) { self.failure=error.localizedDescription; return nil; }
        self.failure=nil; self.path=name; self.baseline=data;[self findTarget];
        return name;
    }
    self.failure=@"请先整理草稿文件"; return nil;
}
- (NSDictionary *)taskForProject:(NSString *)mode {
    if (self.isCollection) {self.failure=@"请先选择工作区中的工程";return nil;}
    if (self.isNative) {self.failure=@"原生工程请点打包";return nil;}
    if (![@[@"run",@"check",@"build",@"test"] containsObject:mode]) {self.failure=@"请在源码中使用此功能";return nil;}
    NSData *data=[self read:[self.path stringByAppendingPathComponent:@"project.pbxproj"]];
    if (![data isEqual:self.baseline]) {self.failure=@"工程清单已变动，请刷新";return nil;}
    OrchidProject *project=[self parseProject:data path:self.path];
    if (!project || project.note) {self.failure=project.note ?: @"工程无效";return nil;}
    if (![self.memberPaths isEqual:project.paths]) {self.failure=@"源文件清单已变动，请刷新";return nil;}
    NSMutableArray *files=[NSMutableArray new];
    NSString *folder=self.path.stringByDeletingLastPathComponent;
    NSUInteger total=0;
    for (NSString *relative in project.paths) {
        NSString *path=folder.length?[folder stringByAppendingPathComponent:relative]:relative;
        NSData *content=[self read:path];
        if (!content) { self.failure=[@"无法读取 " stringByAppendingString:relative];return nil; }
        total+=content.length;
        if (total>131072) {self.failure=@"源代码总量超过 128 KiB";return nil;}
        NSString *text=[[NSString alloc] initWithData:content encoding:NSUTF8StringEncoding];
        if (!text || [content rangeOfData:[NSData dataWithBytes:"\0" length:1] options:0 range:NSMakeRange(0,content.length)].location!=NSNotFound) {
            self.failure=@"工程源文件含无效文本";return nil;
        }
        [files addObject:@{@"filename":files.count?relative:@"main.swift",@"content":text,@"path":path}];
    }
    self.failure=nil;
    return @{@"files":files,@"input":@"",@"mode":mode,@"target":project.name ?: @""};
}
- (NSDictionary *)taskFor:(NSString *)source mode:(NSString *)mode {
    if (self.isProject) return [self taskForProject:mode];
    if (![self.path.pathExtension.lowercaseString isEqual:@"swift"]) { self.failure=@"请选择 Swift 源文件"; return nil; }
    if (!source || ![source lengthOfBytesUsingEncoding:NSUTF8StringEncoding]) { self.failure=@"请先输入 Swift 代码"; return nil; }
    NSString *folder=self.path.stringByDeletingLastPathComponent;
    NSMutableArray *files=[NSMutableArray arrayWithObject:@{@"filename":@"main.swift",@"content":source,@"path":self.path}];
    NSString *input=@"";
    NSUInteger total=[source lengthOfBytesUsingEncoding:NSUTF8StringEncoding];
    if (folder.length && [self.path.lastPathComponent isEqual:@"main.swift"]) {
        NSString *path=[self.root stringByAppendingPathComponent:folder];
        NSArray *entries=[NSFileManager.defaultManager contentsOfDirectoryAtPath:path error:nil];
        if (!entries || ![entries containsObject:@"main.swift"]) { self.failure=@"主文件已变动，请刷新";return nil; }
        for (NSString *file in [entries sortedArrayUsingSelector:@selector(compare:)]) {
            BOOL stdinFile=[file isEqual:@"stdin.txt"];
            if ([file hasPrefix:@"."] || [file isEqual:@"main.swift"] || (!stdinFile && ![file.pathExtension isEqual:@"swift"])) continue;
            if (!stdinFile && files.count>=12) { self.failure=@"工程最多 12 个 Swift 文件";return nil; }
            NSString *relative=[folder stringByAppendingPathComponent:file];
            NSData *data=[self read:relative];
            NSString *text=data ? [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding] : nil;
            if (!text || [data rangeOfData:[NSData dataWithBytes:"\0" length:1] options:0 range:NSMakeRange(0,data.length)].location!=NSNotFound) {
                self.failure=[@"无法读取 " stringByAppendingString:file];return nil;
            }
            if (stdinFile) {
                if (data.length>16384) {self.failure=@"标准输入超过 16 KiB";return nil;}
                input=text;
            } else {
                total+=data.length;
                [files addObject:@{@"filename":file,@"content":text,@"path":relative}];
            }
        }
    }
    if (total>131072) { self.failure=@"源代码总量超过 128 KiB";return nil; }
    self.failure=nil;
    return @{@"files":files,@"input":input,@"mode":mode,@"inputPath":folder.length && [self.path.lastPathComponent isEqual:@"main.swift"]?[folder stringByAppendingPathComponent:@"stdin.txt"]:@""};
}
- (NSString *)exportProgram:(NSData *)data {
    if (data.length<8 || data.length>96*1024*1024 || memcmp(data.bytes,"\0asm\1\0\0\0",8)) {
        self.failure=@"无效的 WebAssembly 程序";return nil;
    }
    NSString *stem=self.path.lastPathComponent.stringByDeletingPathExtension;
    if (!stem.length || [stem hasPrefix:@"."] || stem.length>80) stem=@"Orchid";
    for (int i=1;i<=999;i++) {
        NSString *name=[NSString stringWithFormat:@"%@-%02d.wasm",stem,i];
        NSString *path=[self.root stringByAppendingPathComponent:name];
        if ([NSFileManager.defaultManager fileExistsAtPath:path]) continue;
        NSError *error=nil;
        if (![data writeToFile:path options:NSDataWritingWithoutOverwriting error:&error]) {
            self.failure=error.localizedDescription;return nil;
        }
        self.failure=nil;return name;
    }
    self.failure=@"请先整理导出目录";return nil;
}
- (BOOL)save:(NSString *)source {
    if (self.isProject) {self.failure=@"工程摘要只读";return NO;}
    NSData *data=[source dataUsingEncoding:NSUTF8StringEncoding];
    if (!data || data.length>limit) { self.failure=@"请将文件限制在 256 KB 内"; return NO; }
    NSString *name=self.path;
    if (!name) { self.failure=@"请先新建文件"; return NO; }
    NSURL *url=[NSURL fileURLWithPath:[self.root stringByAppendingPathComponent:name]];
    NSFileCoordinator *coordinator=[[NSFileCoordinator alloc] initWithFilePresenter:nil];
    NSError *error=nil;
    __block BOOL saved=NO;
    [coordinator coordinateWritingItemAtURL:url options:0 error:&error byAccessor:^(NSURL *dest) {
        NSData *old=[self read:name];
        if (![old isEqualToData:self.baseline]) { self.failure=@"原文件已变动，请存副本"; return; }
        NSError *e=nil;
        saved=[data writeToURL:dest options:NSDataWritingAtomic error:&e];
        if (!saved) self.failure=e.localizedDescription;
        else {self.baseline=data; self.failure=nil;}
    }];
    if (error) self.failure=error.localizedDescription;
    return saved;
}
@end
