// Test only the fixtures built next to this temporary probe. No user input.
#include <dlfcn.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <mach-o/dyld.h>
#include <mach-o/loader.h>
#include <TargetConditionals.h>
typedef int (*Entry)(int);

static uint32_t platform(void *fn) {
    Dl_info info={0};
    if (!dladdr(fn,&info) || !info.dli_fbase) return 0;
    const struct mach_header_64 *h=info.dli_fbase;
    if (h->magic!=MH_MAGIC_64 || h->cputype!=CPU_TYPE_ARM64) return 0;
    uint32_t space=h->sizeofcmds;
    const unsigned char *next=(const unsigned char *)(h+1);
    for (uint32_t i=0;i<h->ncmds && space>=sizeof(struct load_command);i++) {
        const struct load_command *cmd=(const struct load_command *)next;
        if (cmd->cmdsize<sizeof(*cmd) || cmd->cmdsize>space) return 0;
        if (cmd->cmd==LC_BUILD_VERSION && cmd->cmdsize>=sizeof(struct build_version_command))
            return ((const struct build_version_command *)cmd)->platform;
        space-=cmd->cmdsize;
        next+=cmd->cmdsize;
    }
    return 0;
}

static const char *category(const char *s) {
    if (!s || !s[0]) return "none";
    if (strstr(s,"incompatible platform") || strstr(s,"different platform")) return "platform";
    if (strstr(s,"incompatible arch") || strstr(s,"compatible arch")) return "arch";
    if (strstr(s,"Library not loaded:")) return "dependency";
    if (strstr(s,"Symbol not found:")) return "symbol";
    if (strstr(s,"code signature")) return "signature";
    if (strstr(s,"no such file")) return "missing";
    return "other";
}
int main(int argc,char **argv) {
    if (argc!=2 || strlen(argv[1])!=1 || argv[1][0]<'0' || argv[1][0]>'6') return 2;
    // No supplied file paths, search overrides, or Apple-owned test libraries.
    const char *names[]={"Control-mac.dylib","Control-sim.dylib","MissingControl.dylib",
                        "OwnMacFoundation.dylib","OwnSimFoundation.dylib","OwnMacWindow.dylib","OwnSimView.dylib"};
    int i=argv[1][0]-'0';
    char self[PATH_MAX],primary[PATH_MAX],scratch[PATH_MAX];
    uint32_t n=sizeof(self);
    if (_NSGetExecutablePath(self,&n) || !realpath(self,primary)) return 3;
    char *slash=strrchr(primary,'/');
    if (!slash) return 3;
    slash[1]=0;
    if (strlcat(primary,names[i],sizeof(primary))>=sizeof(primary)) return 3;
    if (i!=2 && (!realpath(primary,scratch) || strcmp(primary,scratch))) return 4;
    dlerror();
    int pre=dlopen_preflight(primary);
    const char *preReason=category(dlerror());
    dlerror();
    void *h=dlopen(primary,RTLD_LOCAL|RTLD_NOW);
    const char *reason=category(dlerror());
    Entry call=h?(Entry)dlsym(h,"orchid_preflight_control"):NULL;
    Dl_info owner={0};
    int found=call && dladdr((void *)call,&owner) && owner.dli_fname &&
        realpath(owner.dli_fname,scratch) && !strcmp(primary,scratch);
    int actual=found?call(41):0;
    int plat=found?(int)platform((void *)call):0;
    printf("{\"index\":%d,\"simulator\":%d,\"main\":%u,\"fixture\":%d,\"preflight\":%d,\"preReason\":\"%s\","
           "\"opened\":%d,\"reason\":\"%s\",\"verifiedOwner\":%d,\"answer\":%d}\n",
           i,TARGET_OS_SIMULATOR,platform((void *)main),plat,pre,preReason,h!=NULL,reason,found,actual);
    fflush(stdout);
    if (h) dlclose(h);
    return 0;
}
