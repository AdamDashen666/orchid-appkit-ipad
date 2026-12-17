// Compiled inside the editor's mobile adapter only. Never read a profile,
// project, device identifier or login. All observations stay in Documents.
#import <CommonCrypto/CommonDigest.h>
#include <string.h>

static NSString *componentDigest(const void *bytes,NSUInteger length) {
    if (!bytes || !length || length>UINT32_MAX) return @"";
    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
    if (!CC_SHA256(bytes,(CC_LONG)length,digest)) return @"";
    NSMutableString *hex=[NSMutableString stringWithCapacity:64];
    for (NSUInteger i=0;i<sizeof(digest);++i) [hex appendFormat:@"%02x",digest[i]];
    return hex;
}
static NSString *componentCode(NSString *binary) {
    // Avoid allocating another copy of the Swift compiler. Code signing
    // changes the end of a binary, so measure the instruction section only.
    NSData *raw=[NSData dataWithContentsOfFile:binary options:NSDataReadingMappedAlways error:NULL];
    const struct mach_header_64 *header=raw.bytes;
    if (raw.length<sizeof(*header) || header->magic!=MH_MAGIC_64 || header->cputype!=CPU_TYPE_ARM64 ||
        header->sizeofcmds>raw.length-sizeof(*header) || header->ncmds>4096) return @"";
    NSUInteger end=sizeof(*header)+header->sizeofcmds, offset=sizeof(*header);
    const char *bytes=raw.bytes;
    NSString *text=@"";
    for (unsigned i=0;i<header->ncmds;i++) {
        if (end-offset<sizeof(struct load_command)) return @"";
        const struct load_command *cmd=(const void *)(bytes+offset);
        if (cmd->cmdsize<8 || cmd->cmdsize%8 || cmd->cmdsize>end-offset) return @"";
        if (cmd->cmd==LC_SEGMENT_64) {
            const struct segment_command_64 *seg=(const void *)cmd;
            if (cmd->cmdsize<sizeof(*seg) || seg->nsects>(cmd->cmdsize-sizeof(*seg))/sizeof(struct section_64)) return @"";
            const struct section_64 *s=(const void *)(seg+1);
            for (unsigned k=0;k<seg->nsects;k++) {
                if (strncmp(s[k].segname,"__TEXT",16) || strncmp(s[k].sectname,"__text",16)) continue;
                if (text.length || s[k].offset<end || s[k].offset>raw.length || s[k].size>raw.length-s[k].offset) return @"";
                text=componentDigest(bytes+s[k].offset,s[k].size);
            }
        }
        offset+=cmd->cmdsize;
    }
    return offset==end?text:@"";
}

static NSDictionary *componentSpecs(NSBundle *bundle) {
    NSFileManager *fm=NSFileManager.defaultManager;
    NSString *root=bundle.resourcePath;
    NSMutableArray<NSString *> *lines=[NSMutableArray array];
    for (NSString *name in [fm contentsOfDirectoryAtPath:root error:NULL]) {
        if (![name hasPrefix:@"SwiftBuild_"] || ![name.pathExtension isEqual:@"bundle"]) continue;
        NSString *folder=joinNative(root,name);
        for (NSString *file in [fm enumeratorAtPath:folder]) {
            if (![file.pathExtension isEqual:@"xcspec"]) continue;
            NSData *data=[NSData dataWithContentsOfFile:joinNative(folder,file) options:NSDataReadingMappedIfSafe error:NULL];
            [lines addObject:[NSString stringWithFormat:@"%@/%@\t%@\n",name,file,componentDigest(data.bytes,data.length)]];
        }
    }
    [lines sortUsingComparator:^NSComparisonResult(NSString *a,NSString *b){
        return [a compare:b options:NSLiteralSearch];
    }];
    NSData *joined=[[lines componentsJoinedByString:@""] dataUsingEncoding:NSUTF8StringEncoding];
    return @{@"count":@(lines.count),@"digest":componentDigest(joined.bytes,joined.length)};
}
static BOOL componentWrite(NSString *dir,NSData *data,NSString **name) {
    if (!data.length || !dir.length) return NO;
    for (NSUInteger i=1;i<=999;i++) {
        NSString *file=[NSString stringWithFormat:@"Orchid-components-%02lu.json",(unsigned long)i];
        NSError *err=nil;
        if ([data writeToFile:joinNative(dir,file) options:NSDataWritingWithoutOverwriting error:&err]) {
            *name=file;
            return YES;
        }
        if (![err.domain isEqual:NSCocoaErrorDomain] || err.code!=NSFileWriteFileExistsError) return NO;
    }
    return NO;
}

@implementation OrchidComponentCheck
+ (void)inspectComponents:(void (^)(BOOL,NSString *))completion {
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
        @autoreleasepool {
            NSBundle *app=NSBundle.mainBundle;
            AvailableTools engine={0};
            NSArray *names=@[@"Orchid",@"AppKitShim",@"OrcCC",@"OrchidPlan"];
            NSArray *active=@[@YES,@((BOOL)(NSClassFromString(@"NSApplication")!=Nil)),
                              @(tools(&engine)),@((BOOL)(serviceClass()!=Nil))];
            NSMutableDictionary *checks=[NSMutableDictionary dictionary];
            NSMutableString *view=[NSMutableString stringWithString:@"本机组件检查\n\n"];
            BOOL ok=YES;
            for (NSUInteger k=0;k<names.count;k++) {
                NSString *key=names[k];
                NSString *path=k?joinNative(app.privateFrameworksPath,[NSString stringWithFormat:@"%@.framework/%@",key,key]):app.executablePath;
                NSString *fingerprint=path.length?componentCode(path):@"";
                BOOL ready=[active[k] boolValue];
                checks[key]=@{@"ready":@(ready),@"text":fingerprint};
                [view appendFormat:@"%-12s %@\n",key.UTF8String,!ready?@"未载入":fingerprint.length?@"已载入":@"无法读取代码段"];
                ok=ok && ready && fingerprint.length==64;
            }
            NSDictionary *specs=componentSpecs(app);
            NSUInteger count=[specs[@"count"] unsignedIntegerValue];
            [view appendFormat:@"构建规则     %lu / 132\n",(unsigned long)count];
            ok=ok && count==132 && [specs[@"digest"] length]==64;
            NSDictionary *report=@{@"schema":@1,@"build":[app objectForInfoDictionaryKey:@"CFBundleVersion"]?:@"",
                @"target":TARGET_OS_SIMULATOR?@"simulator":@"device",@"components":checks,@"specs":specs};
            NSData *payload=[NSJSONSerialization dataWithJSONObject:report options:NSJSONWritingSortedKeys|NSJSONWritingPrettyPrinted error:NULL];
            NSString *folder=[NSSearchPathForDirectoriesInDomains(NSDocumentDirectory,NSUserDomainMask,YES) firstObject];
            NSString *file=nil;
            if (componentWrite(folder,payload,&file))
                [view appendFormat:@"\n已存入本机 Orchid 文件夹\n%@\n",file];
            else { [view appendString:@"\n报告写入失败\n"]; ok=NO; }
            [view appendString:@"\n仅检查组件载入和规则数量。可在电脑上比对代码与规则哈希。\n不读取工程、签名证书或设备标识。"];
            dispatch_async(dispatch_get_main_queue(),^{ completion(ok,view); });
        }
    });
}
@end
