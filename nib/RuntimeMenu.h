/* Read the lab's compiled Mac menu resource without constructing archived classes.
 * A deliberately small schema: one application, one menu outlet, two approved commands.
 * All text in the returned model is copied. The caller owns the input bytes.
 */
#ifndef ORCHID_RUNTIME_MENU_H
#define ORCHID_RUNTIME_MENU_H
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
typedef struct {char title[128],key[8],action[24];} OrchidCommand;
typedef struct {char title[128];OrchidCommand commands[2];} OrchidMenu;
typedef struct {const uint8_t *p;size_t n;} OrchSlice;
typedef struct {uint32_t first,count,type;} OrchObject;
typedef struct {uint32_t key,ref;OrchSlice bytes;uint8_t tag;} OrchField;
typedef struct {
    OrchObject objects[1024];
    OrchField fields[6144];
    OrchSlice keys[512],classes[128];
    uint32_t count;
} OrchTable;

static int orchTake(OrchSlice *s,size_t len,OrchSlice *out) {
    if (len>s->n) return 0;
    if (out) {out->p=s->p;out->n=len;}
    s->p+=len;s->n-=len;
    return 1;
}
static uint32_t orchU32(const uint8_t *p) {
    return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);
}
static int orchVar(OrchSlice *s,uint32_t *out) {
    uint32_t v=0;
    for (unsigned shift=0;shift<=28;shift+=7) {
        if (!s->n) return 0;
        uint8_t b=*s->p++;
        --s->n;
        if (shift==28 && (b & 0x70u)) return 0;
        v|=(uint32_t)(b&127u)<<shift;
        if (b&128u) {*out=v;return 1;}
    }
    return 0;
}
static int orchEq(OrchSlice s,const char *literal) {
    size_t n=strlen(literal);
    return n && s.n==n && !memcmp(s.p,literal,n);
}
static int orchTables(const uint8_t *p,size_t n,OrchTable *t) {
    if (!p || n<50 || n>1048576 || memcmp(p,"NIBArchive",10) || orchU32(p+10)!=1) return 0;
    uint32_t objects=orchU32(p+18),a=orchU32(p+22),keys=orchU32(p+26),b=orchU32(p+30);
    uint32_t fields=orchU32(p+34),c=orchU32(p+38),classes=orchU32(p+42),d=orchU32(p+46);
    if (!objects || !keys || !fields || !classes || objects>1024 || keys>512 || fields>6144 || classes>128 ||
        a!=50 || a>=b || b>=c || c>=d || d>=n) return 0;
    t->count=objects;
    OrchSlice s={p+d,n-d};
    uint32_t i,len,x;
    for (i=0;i<classes;i++) {
        if (!orchVar(&s,&len) || !len || !orchVar(&s,&x) || x>s.n/4 ||
            !orchTake(&s,(size_t)x*4,NULL) || !orchTake(&s,len,&t->classes[i])) return 0;
        OrchSlice *name=&t->classes[i];
        if (name->p[len-1]!=0 || memchr(name->p,0,len-1)) return 0;
        --name->n;
    }
    if (s.n) return 0;
    s.p=p+b;s.n=c-b;
    for (i=0;i<keys;i++)
        if (!orchVar(&s,&len) || !orchTake(&s,len,&t->keys[i])) return 0;
    if (s.n) return 0;
    s.p=p+c;s.n=d-c;
    for (i=0;i<fields;i++) {
        OrchField *v=&t->fields[i];
        if (!orchVar(&s,&v->key) || v->key>=keys || !s.n) return 0;
        v->tag=*s.p++;--s.n;
        if (v->tag==8) {
            if (!orchVar(&s,&len) || !orchTake(&s,len,&v->bytes)) return 0;
        } else if (v->tag==10) {
            if (s.n<4) return 0;
            v->ref=orchU32(s.p);
            if (v->ref>=objects || !orchTake(&s,4,NULL)) return 0;
        } else {
            static const uint8_t widths[]={1,2,4,8,0,0,4,8,0,0};
            if (v->tag>=sizeof(widths) || !orchTake(&s,widths[v->tag],NULL)) return 0;
        }
    }
    if (s.n) return 0;
    s.p=p+a;s.n=b-a;
    for (i=0;i<objects;i++) {
        OrchObject *o=&t->objects[i];
        if (!orchVar(&s,&o->type) || o->type>=classes || !orchVar(&s,&o->first) ||
            !orchVar(&s,&o->count) || o->first>fields || o->count>fields-o->first) return 0;
    }
    return s.n==0;
}
static int orchKind(const OrchTable *t,uint32_t id,const char *kind) {
    return id<t->count && orchEq(t->classes[t->objects[id].type],kind);
}
static const OrchField *orchGet(const OrchTable *t,uint32_t id,const char *key) {
    if (id>=t->count) return NULL;
    const OrchField *v=NULL;
    OrchObject o=t->objects[id];
    for (uint32_t i=0;i<o.count;i++) {
        const OrchField *f=&t->fields[o.first+i];
        if (!orchEq(t->keys[f->key],key)) continue;
        if (v) return NULL;
        v=f;
    }
    return v;
}
static uint32_t orchRef(const OrchTable *t,uint32_t id,const char *key) {
    const OrchField *v=orchGet(t,id,key);
    return v && v->tag==10?v->ref:UINT32_MAX;
}
static int orchText(const OrchTable *t,uint32_t id,const char *key,char *out,size_t cap) {
    uint32_t string=orchRef(t,id,key);
    if (!orchKind(t,string,"NSString")) return 0;
    const OrchField *v=orchGet(t,string,"NS.bytes");
    if (!v || v->tag!=8 || !v->bytes.n || v->bytes.n>=cap || memchr(v->bytes.p,0,v->bytes.n)) return 0;
    memcpy(out,v->bytes.p,v->bytes.n);
    out[v->bytes.n]=0;
    return 1;
}
static uint32_t orchOutlet(const OrchTable *t,uint32_t owner,const char *key) {
    uint32_t found=UINT32_MAX;
    char label[48];
    for (uint32_t i=0;i<t->count;i++) {
        if (!orchKind(t,i,"NSNibOutletConnector") || orchRef(t,i,"NSSource")!=owner) continue;
        if (!orchText(t,i,"NSLabel",label,sizeof(label)) || strcmp(label,key)) continue;
        if (found!=UINT32_MAX) return UINT32_MAX;
        found=orchRef(t,i,"NSDestination");
        if (found==UINT32_MAX) return UINT32_MAX;
    }
    return found;
}
static int orchModel(const OrchTable *t,OrchidMenu *value) {
    if (!orchKind(t,0,"NSObject")) return 0;
    uint32_t data=orchRef(t,0,"IB.objectdata"),root=orchRef(t,data,"NSRoot");
    char cls[64];
    if (!orchKind(t,data,"NSIBObjectData") || !orchKind(t,root,"NSCustomObject") ||
        !orchText(t,root,"NSClassName",cls,sizeof(cls)) || strcmp(cls,"NSApplication")) return 0;
    uint32_t delegate=orchOutlet(t,root,"delegate");
    if (!orchKind(t,delegate,"NSCustomObject") || !orchText(t,delegate,"NSClassName",cls,sizeof(cls)) ||
        strcmp(cls,"StudioMenuDelegate")) return 0;
    uint32_t menu=orchOutlet(t,delegate,"fileCommands"),items=orchRef(t,menu,"NSMenuItems");
    if (!orchKind(t,menu,"NSMenu") || !orchText(t,menu,"NSTitle",value->title,sizeof(value->title)) ||
        !(orchKind(t,items,"NSArray") || orchKind(t,items,"NSMutableArray"))) return 0;
    const OrchObject array=t->objects[items];
    unsigned used=0,actions=0;
    for (uint32_t i=0;i<array.count;i++) {
        const OrchField *v=&t->fields[array.first+i];
        if (!orchEq(t->keys[v->key],"UINibEncoderEmptyKey")) continue;
        if (v->tag!=10 || !orchKind(t,v->ref,"NSMenuItem") || used>=2) return 0;
        OrchidCommand *cmd=&value->commands[used++];
        if (!orchText(t,v->ref,"NSTitle",cmd->title,sizeof(cmd->title)) ||
            !orchText(t,v->ref,"NSKeyEquiv",cmd->key,sizeof(cmd->key))) return 0;
        unsigned connections=0;
        for (uint32_t j=0;j<t->count;j++) {
            if (!orchKind(t,j,"NSNibControlConnector") || orchRef(t,j,"NSSource")!=v->ref) continue;
            if (++connections>1 || orchRef(t,j,"NSDestination")!=delegate ||
                !orchText(t,j,"NSLabel",cmd->action,sizeof(cmd->action))) return 0;
        }
        if (connections!=1) return 0;
        if (!strcmp(cmd->action,"openSample:")) actions|=1;
        else if (!strcmp(cmd->action,"countLines:")) actions|=2;
        else return 0;
    }
    return used==2 && actions==3;
}
static int orchidReadMenu(const uint8_t *p,size_t n,OrchidMenu *menu) {
    if (!menu || !p || n<50 || n>1048576) return 0;
    OrchTable *table=(OrchTable *)calloc(1,sizeof(*table));
    if (!table) return 0;
    OrchidMenu copy={0};
    int ok=orchTables(p,n,table) && orchModel(table,&copy);
    free(table);
    if (ok) *menu=copy;
    return ok;
}
#endif
