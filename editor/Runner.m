#import "Runner.h"
#import <WebKit/WebKit.h>

// Only this shim method is platform-specific. The WebKit API is shared.
@interface NSView (OrchidBrowser)
- (void)attachCompiler:(WKWebView *)browser;
@end

@interface OrchidRunner () <WKScriptMessageHandlerWithReply, WKNavigationDelegate>
@property (nonatomic,weak) NSView *host;
@property (nonatomic,strong) WKWebView *browser;
@property (nonatomic,strong) NSDictionary *pending;
@property (nonatomic,strong) NSDictionary *snapshot;
@property (nonatomic) BOOL retried,executing;
@property (nonatomic) NSUInteger operations;
@property (nonatomic,copy) void (^step)(NSString *,NSString *);
@property (nonatomic,copy) void (^finish)(NSDictionary *);
@property (nonatomic) NSInteger sequence;
@property (nonatomic) BOOL ready;
@property (nonatomic,strong) NSTimer *timer;
@property (nonatomic,strong) NSData *data;
@property (nonatomic,strong) NSMutableData *exported;
@property (nonatomic,copy) NSString *resource;
@end

@implementation OrchidRunner
- (instancetype)initWithHost:(NSView *)host {
    if ((self=[super init])) _host=host;
    return self;
}
- (BOOL)busy { return self.finish!=nil; }
- (NSURL *)base {
    return [NSBundle.mainBundle.resourceURL URLByAppendingPathComponent:@"Compiler" isDirectory:YES];
}
- (void)releasePage {
    [self.browser.configuration.userContentController removeScriptMessageHandlerForName:@"orchid" contentWorld:WKContentWorld.pageWorld];
    self.browser.navigationDelegate=nil;
    [self.browser stopLoading];
    [self.browser removeFromSuperview];
    self.browser=nil; self.ready=NO; self.data=nil; self.resource=nil;self.exported=nil; self.operations=0;
}
- (void)dispose {
    [self.timer invalidate]; self.timer=nil;
    self.finish=nil; self.step=nil; self.pending=nil;
    self.snapshot=nil;
    [self releasePage];
}
- (void)complete:(NSDictionary *)result {
    void (^finish)(NSDictionary *)=self.finish;
    self.finish=nil; self.step=nil; self.pending=nil;
    self.snapshot=nil;
    [self.timer invalidate]; self.timer=nil;
    self.data=nil; self.resource=nil;self.exported=nil;
    if (finish) finish(result);
}
- (void)fail:(NSString *)message {
    NSLog(@"ORCHID runner error %@",message);
    [self releasePage];
    [self complete:@{@"ok":@NO,@"phase":@"engine",@"error":message ?: @"WebKit 错误"}];
}
- (void)stop {
    [self releasePage];
    [self complete:@{@"ok":@NO,@"phase":@"stopped",@"error":@"已停止"}];
}
- (void)timeoutAfter:(NSTimeInterval)seconds {
    [self.timer invalidate];
    __weak typeof(self) weakSelf=self;
    self.timer=[NSTimer scheduledTimerWithTimeInterval:seconds repeats:NO block:^(NSTimer *timer){
        [weakSelf fail:@"已到运行时间上限，任务已停止"];
    }];
}
- (void)submit {
    if (!self.pending || !self.ready) return;
    NSInteger token=self.sequence;
    NSDictionary *args=@{@"task":self.pending,@"jobID":@(token)};
    self.pending=nil;
    __weak typeof(self) weakSelf=self;
    [self.browser callAsyncJavaScript:@"window.dispatchBuild(task,jobID); return true;"
        arguments:args inFrame:nil inContentWorld:WKContentWorld.pageWorld completionHandler:^(id value, NSError *error){
        if (error && weakSelf.sequence==token && weakSelf.busy) [weakSelf fail:error.localizedDescription];
    }];
}
- (void)start:(NSDictionary *)job progress:(void (^)(NSString *,NSString *))step completion:(void (^)(NSDictionary *))finish {
    if (self.busy) { finish(@{@"ok":@NO,@"phase":@"engine",@"error":@"已有任务正在运行"}); return; }
    self.retried=NO;
    self.executing=NO;
    self.snapshot=job.copy;
    BOOL heavy=[job[@"mode"] isEqual:@"test"];
    for (NSDictionary *file in job[@"files"]) {
        NSString *content=file[@"content"];
        if ([content containsString:@"import Foundation"] || [content containsString:@"import Testing"]) heavy=YES;
    }
    if (self.browser && (heavy || self.operations>=4)) {
        NSLog(@"ORCHID worker recycle page after %lu tasks",(unsigned long)self.operations);
        [self releasePage];
    }
    [self begin:job progress:step completion:finish];
}
- (void)begin:(NSDictionary *)job progress:(void (^)(NSString *,NSString *))step completion:(void (^)(NSDictionary *))finish {
    self.sequence++;
    self.operations++;
    self.exported=[job[@"mode"] isEqual:@"build"]?[NSMutableData new]:nil;
    self.step=step; self.finish=finish; self.pending=job;
    [self timeoutAfter:150];
    if (self.ready) { [self submit]; return; }
    WKWebViewConfiguration *config=[WKWebViewConfiguration new];
    config.websiteDataStore=WKWebsiteDataStore.nonPersistentDataStore;
    [config.userContentController addScriptMessageHandlerWithReply:self contentWorld:WKContentWorld.pageWorld name:@"orchid"];
    self.browser=[[WKWebView alloc] initWithFrame:NSMakeRect(0,0,1,1) configuration:config];
    self.browser.navigationDelegate=self;
    if ([self.host respondsToSelector:@selector(attachCompiler:)]) [self.host attachCompiler:self.browser];
    else [self.host addSubview:self.browser];
    NSURL *url=[self.base URLByAppendingPathComponent:@"boot.html"];
    if (![NSFileManager.defaultManager fileExistsAtPath:url.path]) { [self fail:@"缺少本地工具链"]; return; }
    [self.browser loadFileURL:url allowingReadAccessToURL:self.base];
}
- (void)webViewWebContentProcessDidTerminate:(WKWebView *)view {
    if (view!=self.browser) return;
    if (!self.busy) { [self releasePage]; return; }
    // Only replay an immutable snapshot of a pre-execution compile. The program,
    // test and writing of an exported file must never be run a second time.
    if (!self.retried && !self.executing && self.snapshot && !self.exported.length) {
        self.retried=YES;
        NSInteger token=++self.sequence;
        [self releasePage];
        [self.timer invalidate];self.timer=nil;
        NSLog(@"ORCHID worker recycle after system termination");
        if (self.step) self.step(@"recycle",@"system");
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW,NSEC_PER_SEC),dispatch_get_main_queue(),^{
            if (self.busy && self.sequence==token && self.snapshot)
                [self begin:self.snapshot progress:self.step completion:self.finish];
        });
        return;
    }
    [self fail:@"系统已回收编译进程，请减小工程并重试"];
}
- (void)webView:(WKWebView *)view didFailNavigation:(WKNavigation *)nav withError:(NSError *)err {
    if (view==self.browser) [self fail:err.localizedDescription];
}
- (void)webView:(WKWebView *)view didFailProvisionalNavigation:(WKNavigation *)nav withError:(NSError *)err {
    if (view==self.browser) [self fail:err.localizedDescription];
}
- (void)webView:(WKWebView *)view decidePolicyForNavigationAction:(WKNavigationAction *)action decisionHandler:(void (^)(WKNavigationActionPolicy))decisionHandler {
    NSURL *url=action.request.URL;
    BOOL local=url.isFileURL && [url.path isEqual:[self.base URLByAppendingPathComponent:@"boot.html"].path];
    decisionHandler(local ? WKNavigationActionPolicyAllow : WKNavigationActionPolicyCancel);
}
- (void)userContentController:(WKUserContentController *)ctl didReceiveScriptMessage:(WKScriptMessage *)msg replyHandler:(void (^)(id, NSString *))reply {
    if (msg.webView!=self.browser || !msg.frameInfo.isMainFrame || ![msg.body isKindOfClass:NSDictionary.class]) {
        reply(nil,@"Inactive compiler"); return;
    }
    NSDictionary *body=msg.body;
    NSString *type=body[@"type"];
    if ([type isEqual:@"ready"]) {
        self.ready=YES; reply(@YES,nil);
        NSLog(@"ORCHID worker ready"); [self submit]; return;
    }
    if ([type isEqual:@"failure"] && !self.ready) { reply(@YES,nil); [self fail:body[@"msg"]]; return; }
    if (!self.busy || [body[@"id"] integerValue]!=self.sequence) { reply(nil,@"Expired task"); return; }
    if ([type isEqual:@"chunk"]) {
        NSString *payload=body[@"payload"];
        if (!self.exported || ![payload isKindOfClass:NSString.class] || payload.length>524288 ||
            [body[@"offset"] unsignedIntegerValue]!=self.exported.length) {
            reply(nil,@"Invalid export block");return;
        }
        NSData *chunk=[[NSData alloc] initWithBase64EncodedString:payload options:0];
        if (!chunk.length || self.exported.length+chunk.length>96*1024*1024) {
            reply(nil,@"Export data exceeds limit");return;
        }
        [self.exported appendData:chunk];
        reply(@YES,nil);return;
    }
    if ([type isEqual:@"asset"]) {
        NSString *name=body[@"name"];
        if (![@[@"swift-frontend-lsp.wasm.gz",@"swift-sysroot-core.tar.gz",@"wasm-ld.wasm.gz",@"SwiftMacroPlugins.wasm.gz",@"foundation.tar.gz"] containsObject:name]) { reply(nil,@"Unknown asset"); return; }
        if (![self.resource isEqual:name] || !self.data) {
            self.data=[NSData dataWithContentsOfURL:[self.base URLByAppendingPathComponent:name] options:NSDataReadingMappedIfSafe error:nil];
            self.resource=name;
        }
        NSUInteger offset=[body[@"offset"] unsignedIntegerValue], length=self.data.length;
        if (offset>=length) {reply(nil,@"Missing asset data");return;}
        NSUInteger size=MIN(length-offset,(NSUInteger)786432);
        NSString *text=[[self.data subdataWithRange:NSMakeRange(offset,size)] base64EncodedStringWithOptions:0];
        if (offset+size==length) self.data=nil;
        reply(text,nil); return;
    }
    reply(@YES,nil);
    if ([type isEqual:@"progress"]) {
        NSString *phase=body[@"phase"];
        NSLog(@"ORCHID worker %@ %@ %@ms",phase,body[@"detail"],body[@"ms"]);
        if ([phase isEqual:@"prepare"]) self.executing=YES;
        if ([phase isEqual:@"run"]) { self.executing=YES; [self timeoutAfter:15]; }
        if (self.step) self.step(phase,body[@"detail"] ?: @"");
    } else if ([type isEqual:@"result"]) {
        NSDictionary *r=body[@"res"];
        NSLog(@"ORCHID result %@ ok=%@ bytes=%@ files=%@ ms=%@",r[@"phase"],r[@"ok"],r[@"bytes"],r[@"files"],r[@"totalMs"]);
        if (self.exported && [r[@"ok"] boolValue]) {
            if (self.exported.length!=[r[@"bytes"] unsignedIntegerValue] || self.exported.length<8 ||
                memcmp(self.exported.bytes,"\0asm\1\0\0\0",8)) {
                [self fail:@"生成文件不完整"]; return;
            }
            NSMutableDictionary *copy=[r mutableCopy];copy[@"program"]=self.exported;
            [self complete:copy];
        } else [self complete:r];
    } else if ([type isEqual:@"failure"]) [self fail:body[@"msg"]];
}
@end
