#pragma once
#import "Build.h"
#import "Console.h"
#import "Archive.h"
#import <TargetConditionals.h>
#import <mach-o/loader.h>
#import <mach/machine.h>
#import <sys/stat.h>
#import <dlfcn.h>
#import <unistd.h>
#import <fcntl.h>
#import <stdatomic.h>
#include <stdio.h>

typedef int32_t (*Tool)(int32_t,const char *const *);
typedef const char *(*Version)(void);
typedef struct { Tool swift,clang,link; Version version; } AvailableTools;

static BOOL tools(AvailableTools *value) {
    static dispatch_once_t once;
    static AvailableTools t;
    dispatch_once(&once,^{
        NSString *lib=[NSBundle.mainBundle.privateFrameworksPath stringByAppendingPathComponent:@"OrcCC.framework/OrcCC"];
        void *p=dlopen(lib.fileSystemRepresentation,RTLD_NOW|RTLD_LOCAL);
        if (p) {
            t.swift=(Tool)dlsym(p,"xtool_swift_frontend_run");
            t.clang=(Tool)dlsym(p,"xtool_clang_frontend_run");
            t.link=(Tool)dlsym(p,"xtool_lld_macho_run");
            t.version=(Version)dlsym(p,"xtool_compiler_engine_version");
        } else NSLog(@"OrcCC load failed %s",dlerror());
    });
    *value=t;
    return t.swift && t.clang && t.link && t.version;
}
static NSString *joinNative(NSString *folder,NSString *component){return [folder stringByAppendingPathComponent:component];}
static BOOL nativeFile(NSString *path, uint32_t kind, uint32_t platform) {
    NSData *data=[NSData dataWithContentsOfFile:path options:NSDataReadingMappedIfSafe error:nil];
    if (data.length<sizeof(struct mach_header_64)) return NO;
    const struct mach_header_64 *h=data.bytes;
    if (h->magic!=MH_MAGIC_64 || h->cputype!=CPU_TYPE_ARM64 || h->filetype!=kind ||
        h->sizeofcmds>data.length-sizeof(*h)) return NO;
    size_t off=sizeof(*h);
    for (uint32_t i=0;i<h->ncmds;i++) {
        if (off+sizeof(struct load_command)>data.length) return NO;
        const struct load_command *cmd=(const void *)((const char *)data.bytes+off);
        if (cmd->cmdsize<8 || off+cmd->cmdsize>data.length) return NO;
        if (cmd->cmd==LC_BUILD_VERSION && cmd->cmdsize>=sizeof(struct build_version_command))
            return ((const struct build_version_command *)cmd)->platform==platform;
        off+=cmd->cmdsize;
    }
    return NO;
}
static int invokeNative(Tool tool,NSArray<NSString *> *args,NSString *name,NSMutableString *log,NSString *dir) {
    const char **argv=calloc(args.count+1,sizeof(*argv));
    if (!argv) return 99;
    for (NSUInteger i=0;i<args.count;i++) argv[i]=args[i].UTF8String;
    NSString *path=joinNative(dir,@"diagnostic.txt");
    int fd=open(path.fileSystemRepresentation,O_CREAT|O_TRUNC|O_RDWR,0600);
    int saved=dup(STDERR_FILENO);
    BOOL redirect=fd>=0 && saved>=0 && dup2(fd,STDERR_FILENO)>=0;
    CFAbsoluteTime t=CFAbsoluteTimeGetCurrent();
    int status=tool((int32_t)args.count,argv);
    fflush(NULL);
    free(argv);
    if (redirect) dup2(saved,STDERR_FILENO);
    if (saved>=0) close(saved);
    if (fd>=0) close(fd);
    [log appendFormat:@"%@    %d    %.0f ms\n",name,status,1000*(CFAbsoluteTimeGetCurrent()-t)];
    if (redirect) {
        NSFileHandle *h=[NSFileHandle fileHandleForReadingAtPath:path];
        NSData *output=[h readDataOfLength:32768];
        [h closeFile];
        NSString *s=[[NSString alloc] initWithData:output encoding:NSUTF8StringEncoding];
        if (s.length) [log appendString:[orchidConsoleText(s) stringByReplacingOccurrencesOfString:dir.stringByDeletingLastPathComponent withString:@"."]];
    }
    return status;
}
