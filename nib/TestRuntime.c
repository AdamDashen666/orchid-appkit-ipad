#include "RuntimeMenu.h"
#include <stdio.h>
#define CHECK(ok) do {if (!(ok)) {fprintf(stderr,"NIB_CHECK_FAILED %d\n",__LINE__);return 2;}} while(0)
static int swapped(const uint8_t *data,size_t size,const char *old,const char *other,int success) {
    size_t len=strlen(old);
    uint8_t *copy=(uint8_t *)malloc(size);
    if (!copy || len!=strlen(other) || len>size) {free(copy);return 0;}
    memcpy(copy,data,size);
    size_t hits=0;
    for (size_t i=0;i<=size-len;i++) {
        if (memcmp(copy+i,old,len)) continue;
        hits++;memcpy(copy+i,other,len);
    }
    OrchidMenu model={0};
    int ok=hits==1 && orchidReadMenu(copy,size,&model)==success;
    if (success) ok=ok && !strcmp(model.commands[0].title,other);
    free(copy);
    return ok;
}
int main(int argc,char **argv) {
    CHECK(argc==2);
    FILE *file=fopen(argv[1],"rb");
    CHECK(file!=NULL);
    CHECK(fseek(file,0,SEEK_END)==0);
    long size=ftell(file);
    CHECK(size>50 && size<=65536);
    rewind(file);
    size_t n=(size_t)size;
    uint8_t *raw=(uint8_t *)malloc(n);
    CHECK(raw && fread(raw,1,n,file)==n);
    fclose(file);
    OrchidMenu model={0};
    CHECK(orchidReadMenu(raw,n,&model));
    CHECK(!strcmp(model.title,"File"));
    CHECK(!strcmp(model.commands[0].title,"Open Sample") && !strcmp(model.commands[0].key,"o"));
    CHECK(!strcmp(model.commands[1].title,"Count Lines") && !strcmp(model.commands[1].key,"l"));
    CHECK(!strcmp(model.commands[0].action,"openSample:") && !strcmp(model.commands[1].action,"countLines:"));
    for (size_t stop=0;stop<n;stop++) CHECK(!orchidReadMenu(raw,stop,&model));
    CHECK(swapped(raw,n,"openSample:","showSample:",0));
    CHECK(swapped(raw,n,"countLines:","openSample:",0));
    CHECK(swapped(raw,n,"fileCommands","fileCommandz",0));
    CHECK(swapped(raw,n,"StudioMenuDelegate","StudioMenuDelegatX",0));
    CHECK(swapped(raw,n,"Open Sample","Open Source",1));
    CHECK(!strcmp(model.commands[0].title,"Open Sample"));
    printf("RUNTIME_MENU_TABLE_PASS bytes=%lu truncated=%lu rejected=4 changedTitle=1\n",(unsigned long)n,(unsigned long)n);
    free(raw);
    return 0;
}
