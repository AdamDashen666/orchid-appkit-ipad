// This standalone experiment has no entitlement or device package. It only
// runs on the hosted Mac and in a temporary iPad simulator. No command input,
// named service, injected library, external worker, or fallback executable.
#import <Foundation/Foundation.h>
#import <TargetConditionals.h>
#import <dispatch/dispatch.h>
#import <unistd.h>
#import <sys/wait.h>
#import <spawn.h>
#import <errno.h>
#if TARGET_OS_SIMULATOR
#import <UIKit/UIKit.h>
#elif !TARGET_OS_OSX
#error Only macOS and Simulator builds of this test are supported
#endif

@protocol OrchidArithmetic
- (void)multiply:(int)a by:(int)b reply:(void (^)(int,int))answer;
@end
@interface LocalEndpoint : NSObject <NSXPCListenerDelegate,OrchidArithmetic>
@property(strong) NSXPCConnection *server;
@end
@implementation LocalEndpoint
- (void)multiply:(int)a by:(int)b reply:(void (^)(int,int))answer {
    answer(a*b,getpid());
}
- (BOOL)listener:(NSXPCListener *)listener shouldAcceptNewConnection:(NSXPCConnection *)peer {
    if (self.server) return NO;
    self.server=peer;
    peer.exportedInterface=[NSXPCInterface interfaceWithProtocol:@protocol(OrchidArithmetic)];
    peer.exportedObject=self;
    [peer resume];
    return YES;
}
@end

static NSDictionary *messages(void) {
    LocalEndpoint *endpoint=[LocalEndpoint new];
    NSXPCListener *listener=[NSXPCListener anonymousListener];
    listener.delegate=endpoint;
    [listener resume];
    NSXPCConnection *connection=[[NSXPCConnection alloc] initWithListenerEndpoint:listener.endpoint];
    connection.remoteObjectInterface=[NSXPCInterface interfaceWithProtocol:@protocol(OrchidArithmetic)];
    [connection resume];
    dispatch_semaphore_t event=dispatch_semaphore_create(0);
    __block int value=-1;
    __block int pid=-1;
    __block int failure=0;
    id<OrchidArithmetic> remote=[connection remoteObjectProxyWithErrorHandler:^(NSError *error) {
        failure=(int)error.code;
        dispatch_semaphore_signal(event);
    }];
    [remote multiply:6 by:7 reply:^(int result,int server) {
        value=result;
        pid=server;
        dispatch_semaphore_signal(event);
    }];
    BOOL timedOut=dispatch_semaphore_wait(event,dispatch_time(DISPATCH_TIME_NOW,20*NSEC_PER_SEC))!=0;
    NSDictionary *result=@{@"value":@(timedOut?-1:value),@"server":@(timedOut?-1:pid),
        @"error":@(timedOut?-1:failure),@"timeout":@(timedOut)};
    [connection invalidate];
    [listener invalidate];
    [endpoint.server invalidate];
    endpoint.server=nil;
    return result;
}

static char **originalEnvironment;
static NSDictionary *worker(BOOL absent) {
    NSString *original=NSBundle.mainBundle.executablePath;
    if (absent) original=[original.stringByDeletingLastPathComponent stringByAppendingPathComponent:@"NoSuchOrchidWorker"];
    if (!original.length) return @{};
    char *selfPath=(char *)original.fileSystemRepresentation;
    char *params[]={selfPath,"--orchid-product-only",NULL};
    pid_t child=-1;
    int status=posix_spawn(&child,selfPath,NULL,NULL,params,originalEnvironment);
    NSMutableDictionary *report=[@{@"spawn":@(status)} mutableCopy];
    if (status==0) {
        report[@"child"]=@(child);
        int result=0;
        for (int i=0;i<300;i++) {
            pid_t finished=waitpid(child,&result,WNOHANG);
            if (finished==child) {
                if (WIFEXITED(result)) report[@"exit"]=@(WEXITSTATUS(result));
                else if (WIFSIGNALED(result)) report[@"signal"]=@(WTERMSIG(result));
                break;
            }
            if (finished<0 && errno!=EINTR) { report[@"waitError"]=@(errno);break; }
            usleep(50000);
        }
        if (report.count==2) report[@"timeout"]=@YES;
    }
    return report;
}

static NSData *measure(NSString *context) {
    int parent=getpid();
    NSDictionary *xpc=messages();
    NSDictionary *absent=worker(YES);
    NSDictionary *child=worker(NO);
    NSDictionary *all=@{@"context":context,@"pid":@(parent),@"local":@(6*7),
         @"endpoint":xpc,@"absent":absent,@"self":child};
    return [NSJSONSerialization dataWithJSONObject:all options:NSJSONWritingSortedKeys error:NULL];
}

#if TARGET_OS_SIMULATOR
@interface App : UIResponder <UIApplicationDelegate>
@end
@implementation App
@end
@interface RuntimeScene : UIResponder <UIWindowSceneDelegate>
@property(strong) UIWindow *window;
@end
@implementation RuntimeScene
- (void)scene:(UIScene *)scene willConnectToSession:(UISceneSession *)session options:(UISceneConnectionOptions *)options {
    if (![scene isKindOfClass:UIWindowScene.class]) return;
    self.window=[[UIWindow alloc] initWithWindowScene:(UIWindowScene *)scene];
    UIViewController *controller=[UIViewController new];
    controller.view.backgroundColor=UIColor.systemBackgroundColor;
    self.window.rootViewController=controller;
    [self.window makeKeyAndVisible];
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^{
        @autoreleasepool {
            NSData *summary=measure(@"installed-simulator");
            NSURL *parent=[NSFileManager.defaultManager URLsForDirectory:NSDocumentDirectory inDomains:NSUserDomainMask].firstObject;
            [summary writeToURL:[parent URLByAppendingPathComponent:@"metrics.json"] atomically:YES];
        }
    });
}
@end
#endif

int main(int argc,char **argv,char **envp) {
    if (argc>=2 && strcmp(argv[1],"--orchid-product-only")==0) return 6*7;
    originalEnvironment=envp;
    @autoreleasepool {
#if TARGET_OS_SIMULATOR
        return UIApplicationMain(argc,argv,nil,NSStringFromClass(App.class));
#else
        NSData *result=measure(@"mac-command");
        fwrite(result.bytes,1,result.length,stdout);
        fputc('\n',stdout);
        return 0;
#endif
    }
}
