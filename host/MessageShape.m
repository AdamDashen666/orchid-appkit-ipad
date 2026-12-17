// Walk declared method metadata only. Do not resolve or send any tested selector.
#import <Foundation/Foundation.h>
#import <TargetConditionals.h>
#import <objc/runtime.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#if !defined(__arm64__) || !(TARGET_OS_OSX || TARGET_OS_SIMULATOR)
#error Hosted Mac and simulator only
#endif
#include "ReviewedMessages.h"
static NSString *token(char *p) {
    if (!p) abort();
    NSString *s=[NSString stringWithUTF8String:p];
    free(p);
    return s;
}
static NSDictionary *shape(Class receiver, NSString *request) {
    const char *key=request.UTF8String;
    Class current=(*key=='+')?object_getClass(receiver):receiver;
    for (;current;current=class_getSuperclass(current)) {
        unsigned n=0;
        Method *list=class_copyMethodList(current,&n);
        for (unsigned i=0; i<n; i++) {
            Method method=list[i];
            if (strcmp(sel_getName(method_getName(method)),key+1)!=0) continue;
            NSMutableArray *fields=[NSMutableArray arrayWithObject:token(method_copyReturnType(method))];
            for (unsigned k=0;k<method_getNumberOfArguments(method);k++)
                [fields addObject:token(method_copyArgumentType(method,k))];
            NSDictionary *record=@{@"owner":@(class_getName(current)), @"types":fields};
            free(list);
            return record;
        }
        free(list);
    }
    return @{};
}
int main(void) {
    @autoreleasepool {
        NSDictionary *plan=reviewedMessages();
        NSMutableDictionary *classes=[NSMutableDictionary dictionary];
        for (NSString *name in plan) {
            Class c=objc_lookUpClass(name.UTF8String);
            const char *path=c?class_getImageName(c):NULL;
            NSMutableDictionary *methods=[NSMutableDictionary dictionary];
            for (NSString *request in plan[name]) methods[request]=shape(c,request);
            classes[name]=@{@"found":@((BOOL)(c!=Nil)),@"methods":methods,
                            @"image":path?[@(path) lastPathComponent]:@""};
        }
        NSDictionary *data=@{@"classes":classes,@"simulator":@((BOOL)TARGET_OS_SIMULATOR),
             @"system":NSProcessInfo.processInfo.operatingSystemVersionString,
             @"width":@(sizeof(void *)),@"pid":@(getpid())};
        NSData *json=[NSJSONSerialization dataWithJSONObject:data options:NSJSONWritingSortedKeys error:NULL];
        if (!json || fwrite(json.bytes,1,json.length,stdout)!=json.length) return 1;
        fputc('\n',stdout);
        return 0;
    }
}
