#import <AppKit/AppKit.h>
#import "Workspace.h"
#import "Sidebar.h"
#import "Selection.h"
#import "Runner.h"
#import "../native/Build.h"
extern NSInteger EditorLineCount(const char *);
@interface LabSyntax : NSObject
+ (NSString *)check:(NSString *)source;
@end
static BOOL desktopSmoke(void) {
    return !NSClassFromString(@"UIApplication") &&
        [NSProcessInfo.processInfo.arguments containsObject:@"--orchid-smoke-test"];
}

@protocol WindowActions <NSObject>
- (void)toggleSecond;
- (NSString *)dirtySibling:(id)sender;
@end
@interface Desk : NSView <NSTextViewDelegate>
@property(weak) id<WindowActions> owner;
@property(strong) NSButton *split, *typeCheck, *run, *dismiss;
@property(strong) OrchidRunner *runner;
@property(strong) NSTextField *consoleTitle;
@property(strong) NSTextView *console;
@property(strong) NSScrollView *outputArea;
@property BOOL outputVisible;
@property(strong) Workspace *store;
@property(strong) NSTextView *text;
@property(strong) NSScrollView *scroll;
@property(strong) NSView *rail;
@property(strong) NSTextField *brand,*file,*section,*status,*metrics,*place;
@property(strong) NSButton *add,*save,*duplicateButton,*check,*refresh;
@property(strong) NSPopUpButton *fileMenu,*tools,*choiceMenu;
@property(strong) NSButton *completionButton,*exportButton;
@property(strong) NSTextField *destination;
@property(strong) NSDictionary *choiceSnapshot;
@property NSInteger choiceRevision;
@property(strong) OrchidSidebar *sidebar;
@property BOOL dirty,opening,nativeBusy,importing;
@property NSInteger revision;
@end

@implementation Desk
- (BOOL)isFlipped { return YES; }
- (NSTextField *)label:(NSString *)value role:(NSString *)role {
    NSTextField *f=[NSTextField labelWithString:value];
    f.identifier=role; [self addSubview:f]; return f;
}
- (NSButton *)button:(NSString *)name role:(NSString *)role action:(SEL)action {
    NSButton *b=[NSButton buttonWithTitle:name target:self action:action];
    b.identifier=role; [self addSubview:b]; return b;
}
- (instancetype)initWithFrame:(NSRect)frame {
    if (!(self=[super initWithFrame:frame])) return nil;
    _rail=[[NSView alloc] initWithFrame:NSZeroRect]; _rail.identifier=@"rail"; [self addSubview:_rail];
    _sidebar=[[OrchidSidebar alloc] initWithFrame:NSZeroRect];
    [self addSubview:_sidebar];
    __weak Desk *parent=self;
    _sidebar.canOpen=^BOOL{ return [parent canSwitch]; };
    _sidebar.openPath=^(NSString *path){ [parent show:path]; };
    _split=[self button:@"双栏" role:@"split" action:@selector(splitWindow:)];
    _brand=[self label:@"Orchid" role:@"brand"];
    _section=[self label:@"工作区" role:@"section"];
    _place=[self label:@"本机文件" role:@"place"];
    _file=[self label:@"" role:@"file"];
    _status=[self label:@"" role:@"status"];
    _metrics=[self label:@"" role:@"metrics"];
    _add=[self button:@"新建" role:@"new" action:@selector(newFile:)];
    _refresh=[self button:@"刷新" role:@"refresh" action:@selector(reload:)];
    _duplicateButton=[self button:@"存副本" role:@"copy" action:@selector(duplicate:)];
    _save=[self button:@"保存" role:@"save" action:@selector(saveFile:)];
    _check=[self button:@"语法" role:@"check" action:@selector(checkSyntax:)];
    _typeCheck=[self button:@"类型" role:@"types" action:@selector(typeCheckFile:)];
    _run=[self button:@"运行" role:@"run" action:@selector(runFile:)];
    _dismiss=[self button:@"收起" role:@"dismiss" action:@selector(closeConsole:)];
    _consoleTitle=[self label:@"Swift · WebAssembly" role:@"consoleTitle"];
    _outputArea=[[NSScrollView alloc] initWithFrame:frame];
    _outputArea.hasVerticalScroller=YES;
    [self addSubview:_outputArea];
    _console=[[NSTextView alloc] initWithFrame:frame];
    _console.identifier=@"console";
    _console.richText=NO; _console.editable=NO;
    _console.verticallyResizable=YES;
    _console.horizontallyResizable=NO;
    _console.autoresizingMask=NSViewWidthSizable;
    if (!NSClassFromString(@"UIApplication")) _console.font=[NSClassFromString(@"NSFont") monospacedSystemFontOfSize:14 weight:0];
    _outputArea.documentView=_console;
    _runner=[[OrchidRunner alloc] initWithHost:self];
    _fileMenu=[[NSPopUpButton alloc] initWithFrame:NSZeroRect pullsDown:YES];
    _fileMenu.identifier=@"open"; [self addSubview:_fileMenu];
    _tools=[[NSPopUpButton alloc] initWithFrame:NSZeroRect pullsDown:YES];
    _tools.identifier=@"tools"; [self addSubview:_tools];
    NSMenu *toolsMenu=[[NSMenu alloc] initWithTitle:@"工具"];
    [toolsMenu addItemWithTitle:@"工具 ▾" action:NULL keyEquivalent:@""];
    NSMenuItem *select=[toolsMenu addItemWithTitle:@"全选代码" action:@selector(selectSource:) keyEquivalent:@""];
    select.target=self;
    if (NSClassFromString(@"OrchidComponentCheck")) {
        NSMenuItem *inspect=[toolsMenu addItemWithTitle:@"检查本机组件" action:@selector(checkComponents:) keyEquivalent:@""];
        inspect.target=self;
    }
    if (NSClassFromString(@"OrchidMachBuilder")) {
        NSMenuItem *seed=[toolsMenu addItemWithTitle:@"新建 iPad 原生示例" action:@selector(newNative:) keyEquivalent:@""];
        seed.target=self;
        NSMenuItem *pulse=[toolsMenu addItemWithTitle:@"新建多文件 iPad 工程" action:@selector(newPulse:) keyEquivalent:@""];
        pulse.target=self;
    }
    for (NSArray *entry in @[@[@"运行测试",@"test"],@[@"快速帮助",@"hover"],@[@"跳到定义",@"definition"],@[@"查找引用",@"references"],@[@"参数提示",@"signature"],@[@"文件大纲",@"symbols"]]) {
        NSMenuItem *item=[toolsMenu addItemWithTitle:entry[0] action:@selector(useTool:) keyEquivalent:@""];
        item.target=self; item.representedObject=entry[1];
    }
    NSMenuItem *workspace=[toolsMenu addItemWithTitle:@"新建工作区示例" action:@selector(newCollection:) keyEquivalent:@""];
    workspace.target=self;
    NSMenuItem *back=[toolsMenu addItemWithTitle:@"返回工作区" action:@selector(returnToCollection:) keyEquivalent:@""];
    back.target=self;
    _tools.menu=toolsMenu;
    _completionButton=[self button:@"补全" role:@"complete" action:@selector(completeAtCursor:)];
    _exportButton=[self button:@"导出" role:@"export" action:@selector(exportFile:)];
    _destination=[self label:@"Swift 6.3.3  ·  WASI" role:@"destination"];
    _choiceMenu=[[NSPopUpButton alloc] initWithFrame:NSZeroRect pullsDown:YES];
    _choiceMenu.identifier=@"choices"; [self addSubview:_choiceMenu];
    _scroll=[[NSScrollView alloc] initWithFrame:frame];
    _scroll.hasVerticalScroller=YES; [self addSubview:_scroll];
    _text=[[NSTextView alloc] initWithFrame:frame];
    _text.richText=NO;
    _text.editable=YES;
    _text.automaticQuoteSubstitutionEnabled=NO;
    _text.automaticDashSubstitutionEnabled=NO;
    _text.verticallyResizable=YES;
    _text.horizontallyResizable=NO;
    _text.autoresizingMask=NSViewWidthSizable;
    if (!NSClassFromString(@"UIApplication")) _text.font=[NSClassFromString(@"NSFont") monospacedSystemFontOfSize:16 weight:0];
    _text.delegate=self;
    _scroll.documentView=_text;
    NSString *base=NSSearchPathForDirectoriesInDomains(NSDocumentDirectory,NSUserDomainMask,YES).firstObject;
    if (!NSClassFromString(@"UIApplication")) base=[base stringByAppendingPathComponent:@"Orchid Lab"];
    if (desktopSmoke()) base=[NSTemporaryDirectory() stringByAppendingPathComponent:NSUUID.UUID.UUIDString];
    _store=[[Workspace alloc] initAt:base];
    NSString *last=[NSUserDefaults.standardUserDefaults stringForKey:@"lastPath"];
    NSArray *list=_store.files;
    NSString *first=[list containsObject:last ?: @""]?last:([list containsObject:@"Trails.swift"]?@"Trails.swift":list.firstObject);
    if (first) [self show:first];
    else { [self refreshList]; [self update:@"请新建或打开文件"]; }
    return self;
}
- (void)update:(NSString *)message {
    NSString *name=self.store.path.lastPathComponent ?: @"未命名";
    self.file.stringValue=self.dirty ? [name stringByAppendingString:@"  •"] : name;
    self.metrics.stringValue=[NSString stringWithFormat:@"%ld 行    UTF-8",(long)EditorLineCount(self.text.string.UTF8String)];
    self.status.stringValue=message ?: @"";
    NSLog(@"ORCHID %@ %@ %@",name,self.metrics.stringValue,message);
}
- (void)refreshList {
    NSMenu *menu=[[NSMenu alloc] initWithTitle:@"打开"];
    [menu addItemWithTitle:@"打开" action:NULL keyEquivalent:@""];
    for (NSArray *entry in @[@[@"导入单个文件",@NO],@[@"导入工程文件夹",@YES]]) {
        NSMenuItem *item=[menu addItemWithTitle:entry[0] action:@selector(importSelection:) keyEquivalent:@""];
        item.target=self;
        item.representedObject=entry[1];
    }
    NSArray *files=self.store.files;
    [self.sidebar refresh:files selected:self.store.path];
    for (NSString *name in files) {
        NSMenuItem *item=[menu addItemWithTitle:name action:@selector(fromMenu:) keyEquivalent:@""];
        item.target=self;
    }
    self.fileMenu.menu=menu; self.needsLayout=YES;
}
- (void)show:(NSString *)name {
    NSString *source=[self.store open:name];
    if (!source) { [self update:self.store.failure]; return; }
    if (self.runner.busy) [self.runner stop];
    self.outputVisible=NO;
    self.opening=YES;
    self.choiceSnapshot=nil;
    self.text.editable=!self.store.isProject;
    self.text.string=source;
    [self.text setSelectedRange:NSMakeRange(0,0)];
    [self.text scrollRangeToVisible:NSMakeRange(0,0)];
    self.opening=NO;
    self.dirty=NO; self.revision++;
    self.destination.stringValue=self.store.isNative?@"ARM64  ·  iPadOS":@"Swift 6.3.3  ·  WASI";
    self.run.title=self.store.isNative?@"打包":@"运行";
    self.exportButton.title=self.store.isNative?@"IPA":@"导出";
    if (self.store.isCollection) {
        self.run.title=@"选工程";self.destination.stringValue=@"Xcode 工作区";
        self.exportButton.title=@"成员";
    }
    [NSUserDefaults.standardUserDefaults setObject:name forKey:@"lastPath"];
    [self refreshList]; [self update:self.store.isCollection?@"工作区摘要 · 只读":(self.store.isProject?@"工程摘要 · 只读":@"已打开")];
}
- (BOOL)canSwitch {
    if (self.importing) { [self update:@"请等待文件导入完成"];return NO; }
    if (self.nativeBusy) { [self update:@"请等待原生构建完成"];return NO; }
    if (!self.dirty) return YES;
    [self update:@"请先保存或存副本"]; return NO;
}
- (void)importSelection:(NSMenuItem *)sender {
    if (![self canSwitch]) return;
    BOOL directory=[sender.representedObject boolValue];
    NSInteger revision=self.revision;
    self.importing=YES;
    [self update:directory?@"请选择包含工程和源码的文件夹":@"请选择 UTF-8 源文件"];
    NSURL *root=[NSURL fileURLWithPath:self.store.root isDirectory:YES];
    // Let UIKit finish dismissing the menu before presenting the system browser.
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,220*NSEC_PER_MSEC),dispatch_get_main_queue(),^{
        [OrchidSelection chooseFolder:directory start:nil documents:root result:^(NSString *path,NSError *error){
            self.importing=NO;
            if (!path) {
                [self update:error?error.localizedDescription:@"已取消导入"];
                return;
            }
            [self refreshList];
            // A user can keep editing while a provider finishes coordination.
            // Never replace a modified buffer or switch during compilation.
            if (self.dirty || self.revision!=revision || self.nativeBusy || self.runner.busy) {
                [self update:[NSString stringWithFormat:@"已导入 %@，当前编辑已保留",path.pathComponents.firstObject]];
                return;
            }
            [self show:path];
            if ([self.store.path isEqual:path])
                [self update:[NSString stringWithFormat:@"已导入副本 · %@",path.pathComponents.firstObject]];
        }];
    });
}
- (void)fromMenu:(id)sender {
    if ([self canSwitch]) [self show:[sender title]];
}
- (void)reload:(id)sender {
    [self refreshList];
    if (![self canSwitch]) return;
    if (self.store.path) [self show:self.store.path]; else [self update:@"已刷新"];
}
- (void)splitWindow:(id)sender { [self.owner toggleSecond]; }
- (void)newFile:(id)sender {
    if (![self canSwitch]) return;
    NSString *name=[self.store create:@""];
    if (name) [self show:name]; else [self update:self.store.failure];
}
- (void)duplicate:(id)sender {
    if (self.nativeBusy) { [self update:@"请等待原生构建完成"];return; }
    NSString *name=[self.store create:self.text.string];
    if (name) [self show:name]; else [self update:self.store.failure];
}
- (void)saveFile:(id)sender {
    if (!self.store.path) { [self duplicate:nil]; return; }
    if ([self.store save:self.text.string]) {
        self.dirty=NO; [self update:@"已保存"];
    } else [self update:self.store.failure];
}
- (void)textDidChange:(NSNotification *)note {
    if (self.opening) return;
    self.dirty=YES; self.revision++;
    self.choiceSnapshot=nil; self.needsLayout=YES;
    [self update:@"未保存"];
}
- (void)selectSource:(id)sender {
    if (self.nativeBusy) { [self update:@"请等待原生构建完成"];return; }
    [self.text selectAll:nil];
    [self update:@"已全选"];
}
- (void)useTool:(NSMenuItem *)sender { [self compileMode:sender.representedObject]; }
- (void)completeAtCursor:(id)sender { [self compileMode:@"complete"]; }
- (void)choices:(NSArray *)choices snapshot:(NSDictionary *)snapshot revision:(NSInteger)rev {
    if (!choices.count || self.revision!=rev) return;
    self.choiceSnapshot=snapshot;
    self.choiceRevision=rev;
    NSMenu *menu=[[NSMenu alloc] initWithTitle:@"选择结果"];
    [menu addItemWithTitle:choices.firstObject[@"insert"]?@"插入 ▾":@"定位 ▾" action:NULL keyEquivalent:@""];
    for (NSDictionary *choice in choices) {
        NSMenuItem *item=[menu addItemWithTitle:choice[@"title"] action:@selector(selectChoice:) keyEquivalent:@""];
        item.target=self;item.representedObject=choice;
    }
    self.choiceMenu.menu=menu;
    self.needsLayout=YES;
}
- (void)selectChoice:(NSMenuItem *)item {
    if (!self.choiceSnapshot || self.revision!=self.choiceRevision) { [self update:@"代码已变动，请重新查询"];return; }
    NSDictionary *choice=item.representedObject;
    NSRange r=NSMakeRange([choice[@"start"] unsignedIntegerValue],[choice[@"length"] unsignedIntegerValue]);
    NSString *file=choice[@"file"] ?: @"main.swift";
    NSString *snapshot=nil,*path=nil;
    for (NSDictionary *record in self.choiceSnapshot[@"files"]) if ([record[@"filename"] isEqual:file]) {
        snapshot=record[@"content"]; path=record[@"path"];
    }
    if (!snapshot || r.location>snapshot.length || r.length>snapshot.length-r.location) { [self update:@"无法定位该范围"]; return; }
    if (path && ![self.store.path isEqual:path]) {
        if (![self canSwitch]) return;
        if ([[self.owner dirtySibling:self] isEqual:path]) { [self update:@"请先保存另一栏的更改"];return; }
        Workspace *reader=[[Workspace alloc] initAt:self.store.root];
        if (![[reader open:path] isEqual:snapshot]) { [self update:@"目标文件已变动，请重新查询"];return; }
        [self show:path];
        if (![self.store.path isEqual:path]) return;
    }
    if (![self.text.string isEqual:snapshot]) { [self update:@"代码已变动，请重新查询"];return; }
    if (choice[@"insert"]) {
        if (self.store.isProject || !self.text.editable) { [self update:@"请在可编辑的源码中插入"];return; }
        NSString *expected=[snapshot stringByReplacingCharactersInRange:r withString:choice[@"insert"]];
        [self.text insertText:choice[@"insert"] replacementRange:r];
        if (![self.text.string isEqual:expected]) { [self update:@"请先结束输入法组词"];return; }
        if (self.revision==self.choiceRevision) [self textDidChange:[NSNotification notificationWithName:@"OrchidEdit" object:self.text]];
        [self closeConsole:nil];
        [self update:@"已补全 · 未保存"];
    } else {
        [self closeConsole:nil];
        [self.text setSelectedRange:r];
        [self.text scrollRangeToVisible:r];
        [self update:[NSString stringWithFormat:@"已定位到第 %@ 行",choice[@"line"]]];
    }
}
- (void)closeConsole:(id)sender {
    self.outputVisible=NO;
    self.needsLayout=YES;
}
- (void)newNative:(id)sender {
    if (![self canSwitch]) return;
    NSString *file=[self.store nativeExample];
    if (file) { [self show:file]; [self update:@"原生示例 · 打包后需重签"]; }
    else [self update:self.store.failure];
}
- (void)newPulse:(id)sender {
    if (![self canSwitch]) return;
    NSString *file=[self.store pulseExample];
    if (file) { [self show:file]; [self update:@"多文件示例 · 打包后需重签"]; }
    else [self update:self.store.failure];
}
- (void)newCollection:(id)sender {
    if (![self canSwitch]) return;
    NSString *file=[self.store workspaceExample];
    if (file) [self show:file]; else [self update:self.store.failure];
}
- (void)returnToCollection:(id)sender {
    if (![self canSwitch]) return;
    if (!self.store.lastCollection) { [self update:@"请先打开工作区"];return; }
    [self show:self.store.lastCollection];
}
- (void)selectProject:(NSMenuItem *)item {
    if (![self canSwitch]) return;
    NSString *path=[self.store chooseProject:item.representedObject];
    if (path) [self show:path]; else [self update:self.store.failure];
}
- (void)listProjects {
    if (!self.store.isCollection) return;
    NSMenu *menu=[[NSMenu alloc] initWithTitle:@"工作区工程"];
    [menu addItemWithTitle:@"工程 ▾" action:NULL keyEquivalent:@""];
    NSMutableArray *rows=[NSMutableArray array];
    NSString *folder=self.store.path.stringByDeletingLastPathComponent;
    for (NSString *path in self.store.projects) {
        NSString *relative=folder.length?[path substringFromIndex:folder.length+1]:path;
        [rows addObject:relative];
        NSMenuItem *item=[menu addItemWithTitle:relative action:@selector(selectProject:) keyEquivalent:@""];
        item.target=self;item.representedObject=path;
    }
    self.choiceSnapshot=@{@"projects":self.store.projects};
    self.choiceMenu.menu=menu;
    self.consoleTitle.stringValue=@"请在右侧选择工程";
    self.console.string=[rows componentsJoinedByString:@"\n"];
    self.outputVisible=YES;
    self.needsLayout=YES;
    [self update:@"选择工作区工程"];
}
- (void)buildNative {
    if (self.nativeBusy || self.runner.busy) { [self update:@"已有任务进行中"];return; }
    Class builder=NSClassFromString(@"OrchidMachBuilder");
    if (!builder) { [self update:@"原生编译器仅随 iPad 版提供"];return; }
    NSString *other=[self.owner dirtySibling:self];
    NSDictionary *source=[self.store nativeSources:self.text.string.copy];
    if (!source) { [self update:self.store.failure];return; }
    NSString *folder=self.store.nativeManifest.stringByDeletingLastPathComponent;
    NSMutableArray *files=[NSMutableArray new];
    for (NSString *part in source) {
        NSString *path=folder.length?[folder stringByAppendingPathComponent:part]:part;
        if ([other isEqual:path]) { [self update:@"请先保存另一栏的更改"];return; }
        [files addObject:@{@"filename":part,@"path":path,@"content":source[part]}];
    }
    [self.runner dispose];
    self.nativeBusy=YES;
    self.text.editable=NO;
    self.revision++;
    self.choiceSnapshot=nil;
    self.outputVisible=YES;
    self.needsLayout=YES;
    BOOL planned=[[[NSBundle mainBundle] objectForInfoDictionaryKey:@"CFBundleVersion"] integerValue]>=24;
    self.consoleTitle.stringValue=planned?@"Swift Build  ·  arm64":@"ARM64    Swift 6.3.2 + Clang + LLD";
    self.console.string=@"正在本机生成独立的 iPad 应用…";
    [self update:@"正在构建 IPA"];
    __weak typeof(self) weakSelf=self;
    [builder buildSources:source product:self.store.nativeProduct destination:self.store.root finished:^(NSString *file,NSString *log){
        Desk *desk=weakSelf;
        if (!desk) return;
        desk.nativeBusy=NO;
        desk.text.editable=!desk.store.isProject;
        desk.outputVisible=YES;
        desk.needsLayout=YES;
        desk.console.string=file?[NSString stringWithFormat:@"已保存到本机 Orchid 文件夹\n%@\n\n使用 NB 助手重新签名后再安装。\n当前编辑器未执行生成的应用。\n\n%@",file,log]:log;
        [desk.console setSelectedRange:NSMakeRange(0,0)];
        [desk.console scrollRangeToVisible:NSMakeRange(0,0)];
        if (!file) {
            NSArray *items=[Workspace nativeDiagnostics:log sources:source];
            [desk choices:items snapshot:@{@"files":files} revision:desk.revision];
        }
        [desk update:file?@"IPA 已导出 · 待重签":@"原生构建失败"];
    }];
}
- (void)checkComponents:(id)sender {
    if (self.importing || self.nativeBusy || self.runner.busy) { [self update:@"已有任务进行中"];return; }
    Class checker=NSClassFromString(@"OrchidComponentCheck");
    if (![checker respondsToSelector:@selector(inspectComponents:)]) { [self update:@"未找到组件检查工具"];return; }
    self.nativeBusy=YES;
    self.outputVisible=YES;
    self.choiceSnapshot=nil;
    self.needsLayout=YES;
    self.consoleTitle.stringValue=@"本机组件";
    self.console.string=@"正在核对编译器和构建服务…";
    [self update:@"正在检查组件"];
    __weak typeof(self) weakSelf=self;
    [checker inspectComponents:^(BOOL ready,NSString *summary){
        Desk *desk=weakSelf;
        if (!desk) return;
        desk.nativeBusy=NO;
        desk.outputVisible=YES;
        desk.needsLayout=YES;
        desk.console.string=summary;
        [desk.console setSelectedRange:NSMakeRange(0,0)];
        [desk.console scrollRangeToVisible:NSMakeRange(0,0)];
        [desk update:ready?@"组件检查通过":@"请检查组件和签名"];
    }];
}
- (void)exportFile:(id)sender {
    if (self.store.isCollection) [self listProjects];
    else if (self.store.isNative) [self buildNative];
    else [self compileMode:@"build"];
}
- (void)typeCheckFile:(id)sender { [self compileMode:@"check"]; }
- (void)runFile:(id)sender {
    if (self.runner.busy) { [self.runner stop]; return; }
    if (self.store.isCollection) { [self listProjects];return; }
    if (self.store.isNative) { [self buildNative];return; }
    [self compileMode:@"run"];
}
- (void)compileMode:(NSString *)mode {
    if (self.nativeBusy) { [self update:@"已有任务进行中"];return; }
    if (self.store.isNative) { [self update:@"原生示例请点打包"];return; }
    if (self.runner.busy) { [self update:@"任务进行中，点停止可取消"]; return; }
    NSMutableDictionary *job=[[self.store taskFor:self.text.string.copy mode:mode] mutableCopy];
    if (!job) { [self update:self.store.failure]; return; }
    NSString *other=[self.owner dirtySibling:self];
    if (other && ([[job[@"files"] valueForKey:@"path"] containsObject:other] || [other isEqual:job[@"inputPath"]])) {
        [self update:@"请先保存另一栏的更改"];return;
    }
    NSInteger rev=++self.revision;
    job[@"cursor"]=@(MIN(self.text.string.length,self.text.selectedRange.location));
    self.choiceSnapshot=nil;
    self.outputVisible=YES;
    self.run.title=@"停止";
    self.consoleTitle.stringValue=@"Swift 6.3.3  ·  WebAssembly";
    self.console.string=@"正在准备本地编译器…";
    self.needsLayout=YES;
    [self update:job[@"target"]?[@"工程目标 · " stringByAppendingString:job[@"target"]]:@"本机编译 · 准备中"];
    __weak typeof(self) weakDesk=self;
    [self.runner start:job progress:^(NSString *phase,NSString *detail) {
        Desk *desk=weakDesk;
        NSDictionary *messages=@{@"frontend":@"加载 Swift 编译器",@"sdk":@"装载标准库",@"foundation":@"装载 Foundation",@"macros":@"装载 Swift 宏",@"sourcekit":@"查询 SourceKit",@"check":@"检查类型",@"compile":@"编译",@"linker":@"加载链接器",@"link":@"链接 WebAssembly",@"prepare":@"准备本地程序",@"run":@"执行程序"};
        NSString *step=[phase isEqual:@"recycle"]?@"正在重建编译环境":messages[phase] ?: phase;
        if ([phase isEqual:@"compile"]) step=[NSString stringWithFormat:@"%@ %@",step,detail];
        if ([phase isEqual:@"run"]) [desk update:@"正在运行 · 可停止"];
        desk.console.string=[step stringByAppendingString:@"…"];
    } completion:^(NSDictionary *result) {
        Desk *desk=weakDesk;
        if (!desk) return;
        desk.run.title=@"运行";
        NSString *phase=result[@"phase"];
        BOOL ok=[result[@"ok"] boolValue],check=[mode isEqual:@"check"];
        NSString *message=ok?(check?@"类型检查通过":@"运行完成"):[phase isEqual:@"stopped"]?@"已停止":[phase isEqual:@"compile"]?@"编译失败":[phase isEqual:@"link"]?@"链接失败":@"运行失败";
        if ([phase isEqual:@"test"]) message=ok?@"测试通过":@"测试失败";
        if (result[@"engine"]) message=[phase isEqual:@"complete"]?@"补全结果":@"查询完成";
        NSString *out=result[@"output"] ?: @"",*err=result[@"error"] ?: @"";
        if (ok && [phase isEqual:@"built"] && rev!=desk.revision) {
            message=@"代码已变动，未导出";
            out=@"请重新导出当前版本。";
        } else if (ok && [phase isEqual:@"built"]) {
            NSString *path=[desk.store exportProgram:result[@"program"]];
            message=path?@"已导出":@"导出失败";
            out=path?[NSString stringWithFormat:@"已保存到本机 Orchid 文件夹\n%@\n\nWebAssembly · WASI Preview 1\n已编译和链接，未执行程序。",path]:desk.store.failure;
        }
        if (result[@"totalMs"]) {
            desk.consoleTitle.stringValue=[NSString stringWithFormat:@"Swift · WASI    %@ ms    %@ 个文件%@",result[@"totalMs"],result[@"files"],[result[@"bytes"] integerValue]?[NSString stringWithFormat:@"    %.2f MiB",[result[@"bytes"] doubleValue]/1048576]:@""];
        }
        NSString *body=out.length && err.length ? [NSString stringWithFormat:@"%@\n%@",out,err] : out.length ? out : err;
        if (result[@"engine"]) {
            desk.consoleTitle.stringValue=[NSString stringWithFormat:@"SourceKit    %@ ms",result[@"totalMs"]];
            if (!body.length) body=@"没有结果，请调整光标位置后再试";
        }
        if (result[@"choices"]) [desk choices:result[@"choices"] snapshot:job revision:rev];
        if (!body.length) body=check?@"未发现类型错误":@"程序结束，无标准输出";
        desk.console.string=body;
        [desk.console setSelectedRange:NSMakeRange(0,0)];
        [desk.console scrollRangeToVisible:NSMakeRange(0,0)];
        [desk update:(rev==desk.revision || [mode isEqual:@"build"])?message:@"代码已变动，结果对应上次运行"];
    }];
}
- (void)checkSyntax:(id)sender {
    if (self.nativeBusy) { [self update:@"请等待原生构建完成"];return; }
    if (self.runner.busy) { [self update:@"请先停止当前任务"];return; }
    if (![self.store.path.pathExtension.lowercaseString isEqual:@"swift"]) { [self update:@"请选择 Swift 源文件"]; return; }
    NSString *source=self.text.string.copy;
    if ([source lengthOfBytesUsingEncoding:NSUTF8StringEncoding]>65536) { [self update:@"语法检查限 64 KB"]; return; }
    NSInteger rev=++self.revision;
    [self update:@"正在检查…"];
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0), ^{
        @autoreleasepool {
            NSString *result=[LabSyntax check:source];
            dispatch_async(dispatch_get_main_queue(), ^{
                if (rev==self.revision) [self update:result];
            });
        }
    });
}
- (void)layout {
    [super layout];
    CGFloat w=self.bounds.size.width,h=self.bounds.size.height;
    BOOL narrow=w<720;
    CGFloat left=narrow ? 0 : MIN(242,floor(w*.255));
    self.rail.hidden=self.brand.hidden=self.section.hidden=self.place.hidden=narrow;
    self.rail.frame=NSMakeRect(0,0,left,h);
    self.brand.frame=NSMakeRect(20,14,95,40);
    self.split.frame=narrow ? NSMakeRect(w-72,59,62,36) : NSMakeRect(left-74,14,62,40);
    self.place.frame=NSMakeRect(20,65,160,30);
    self.section.frame=NSMakeRect(20,117,119,34);
    self.refresh.frame=narrow ? NSMakeRect(92,59,62,36):NSMakeRect(left-74,116,62,36);
    self.add.frame=narrow ? NSMakeRect(14,59,72,36):NSMakeRect(15,h-68,left-30,42);
    self.sidebar.hidden=narrow;
    self.sidebar.frame=NSMakeRect(0,158,MAX(1,left),MAX(1,h-238));
    CGFloat panel=w-left;
    BOOL compact=panel<550;
    CGFloat gap=compact?4:8, offset=compact?7:12;
    CGFloat unit=compact?floor((panel-2*offset-5*gap)/6):58;
    CGFloat right=w-offset;
    self.run.frame=NSMakeRect(right-(compact?unit+8:83),12,compact?unit+8:83,40);
    right=NSMinX(self.run.frame)-gap;
    self.typeCheck.frame=NSMakeRect(right-unit,12,unit,40);
    right=NSMinX(self.typeCheck.frame)-gap;
    self.check.frame=NSMakeRect(right-unit,12,unit,40);
    right=NSMinX(self.check.frame)-gap;
    self.save.frame=NSMakeRect(right-(compact?unit:72),12,compact?unit:72,40);
    right=NSMinX(self.save.frame)-gap;
    self.duplicateButton.frame=NSMakeRect(right-(compact?unit:70),12,compact?unit:70,40);
    self.fileMenu.frame=NSMakeRect(left+offset,12,compact?unit-8:74,40);
    CGFloat top=narrow?106:compact?98:68;
    self.tools.frame=NSMakeRect(left+offset,top+2,78,34);
    self.completionButton.frame=NSMakeRect(left+offset+86,top+2,60,34);
    self.exportButton.frame=NSMakeRect(left+offset+154,top+2,60,34);
    self.destination.hidden=panel<398;
    self.destination.frame=NSMakeRect(w-155,top+2,142,34);
    top+=44;
    self.file.frame=narrow?NSMakeRect(161,59,MAX(8,w-237),36):compact?NSMakeRect(left+16,57,panel-32,32):NSMakeRect(left+96,12,MAX(8,NSMinX(self.duplicateButton.frame)-left-98),40);
    self.dismiss.hidden=self.consoleTitle.hidden=self.outputArea.hidden=!self.outputVisible;
    CGFloat remaining=MAX(1,h-top-51);
    CGFloat output=self.outputVisible?MIN(340,MAX(78,remaining*.34)):0;
    output=MIN(output,MAX(0,remaining-45));
    CGFloat edge=top+remaining-output;
    self.scroll.frame=NSMakeRect(left,top,panel,MAX(1,remaining-output));
    self.choiceMenu.hidden=!self.outputVisible || self.choiceSnapshot==nil;
    self.choiceMenu.frame=NSMakeRect(w-158,edge+4,80,30);
    self.consoleTitle.frame=NSMakeRect(left+16,edge+3,MAX(1,panel-(self.choiceSnapshot?184:100)),34);
    self.dismiss.frame=NSMakeRect(w-70,edge+4,57,30);
    self.outputArea.frame=NSMakeRect(left,edge+39,panel,MAX(1,output-39));
    self.status.frame=NSMakeRect(left+18,h-49,MAX(32,w-left-185),38);
    self.metrics.frame=NSMakeRect(w-156,h-49,135,38);
}
@end
@interface EditorDelegate : NSObject <NSApplicationDelegate, WindowActions>
@property(strong) NSWindow *second;
@property(strong) NSWindow *window;
@property(strong) NSAlert *closeQuestion;
@end
@implementation EditorDelegate
- (NSString *)dirtySibling:(id)sender {
    if (!self.second) return nil;
    Desk *other=(Desk *)(self.window.contentView==sender?self.second.contentView:self.window.contentView);
    return other.dirty?other.store.path:nil;
}
- (void)askToClose:(Desk *)other {
    if (self.closeQuestion || !self.second || self.second.contentView!=other) return;
    if (other.importing || other.nativeBusy || other.runner.busy) { [other update:@"请等待任务完成"]; return; }
    NSInteger revision=other.revision;
    NSString *snapshot=[other.text.string copy];
    NSAlert *question=[NSAlert new];
    self.closeQuestion=question;
    question.messageText=@"第二栏有未保存的更改";
    question.informativeText=@"可以先存一份新副本再收起这一栏。原文件会保留。";
    [question addButtonWithTitle:@"继续编辑"];
    [question addButtonWithTitle:@"存副本并收起"];
    __weak typeof(self) weakSelf=self;
    [question beginSheetModalForWindow:self.second completionHandler:^(NSModalResponse response){
        EditorDelegate *owner=weakSelf;
        if (!owner || owner.closeQuestion!=question) return;
        owner.closeQuestion=nil;
        if (owner.second.contentView!=other || !other.dirty) return;
        if (response!=NSAlertSecondButtonReturn) {
            [other update:@"编辑已保留"];
            return;
        }
        if (other.revision!=revision || ![snapshot isEqual:other.text.string] ||
            other.nativeBusy || other.importing || other.runner.busy) {
            [other update:@"内容或任务已变动，编辑已保留"];
            return;
        }
        NSString *name=[other.store create:snapshot];
        if (!name) { [other update:other.store.failure];return; }
        other.dirty=NO;
        [owner toggleSecond];
        [(Desk *)owner.window.contentView update:[@"副本已保存 · " stringByAppendingString:name]];
    }];
}
- (void)toggleSecond {
    if (self.closeQuestion) return;
    Desk *first=(Desk *)self.window.contentView;
    if (self.second) {
        Desk *other=(Desk *)self.second.contentView;
        if (other.dirty && (NSClassFromString(@"OrchidComponentCheck") || !NSClassFromString(@"UIApplication"))) {
            [self askToClose:other];
            return;
        }
        if (![other canSwitch]) return;
        [other.runner dispose];
        [self.second orderOut:nil];
        self.second=nil;
        first.split.title=@"双栏";
        if (!first.dirty) [first reload:nil]; else [first refreshList];
        return;
    }
    if (![first canSwitch]) return;
    NSRect frame=NSMakeRect(50,50,720,700);
    self.second=[[NSWindow alloc] initWithContentRect:frame styleMask:NSWindowStyleMaskTitled|NSWindowStyleMaskResizable backing:NSBackingStoreBuffered defer:NO];
    self.second.title=@"Orchid · 2";
    Desk *desk=[[Desk alloc] initWithFrame:frame];
    desk.owner=self;
    if (first.store.path) [desk show:first.store.path];
    desk.split.title=@"收起";
    first.split.title=@"单栏";
    self.second.contentView=desk;
    [self.second makeKeyAndOrderFront:nil];
}
- (void)applicationDidFinishLaunching:(NSNotification *)n {
    NSRect frame=NSMakeRect(0,0,1050,750);
    self.window=[[NSWindow alloc] initWithContentRect:frame styleMask:NSWindowStyleMaskTitled|NSWindowStyleMaskClosable|NSWindowStyleMaskResizable backing:NSBackingStoreBuffered defer:NO];
    self.window.title=@"Orchid";
    Desk *primary=[[Desk alloc] initWithFrame:frame]; primary.owner=self;
    self.window.contentView=primary;
    [self.window makeKeyAndOrderFront:nil];
    NSLog(@"ORCHID READY");
    if (desktopSmoke()) {
        if (![primary.sidebar selfTest]) { NSLog(@"SIDEBAR_MAC_CHECK_FAILED"); return; }
        [primary show:@"TrailStats/TrailStats.xcodeproj"];
        NSDictionary *job=[primary.store taskFor:primary.text.string mode:@"run"];
        if (!job || !self.window.visible) { NSLog(@"DESKTOP_SMOKE_FAILED %@",primary.store.failure);return; }
        [primary.runner start:job progress:^(NSString *phase,NSString *detail){} completion:^(NSDictionary *result){
            NSLog(@"DESKTOP_SMOKE_RESULT visible=%d ok=%@ files=%@ output=%@ error=%@",self.window.visible,result[@"ok"],result[@"files"],result[@"output"],result[@"error"]);
            if (self.window.visible && [result[@"ok"] boolValue] && [result[@"output"] isEqual:@"Total: 42 km\n"])
                NSLog(@"DESKTOP_APPKIT_PASS");
            [primary.runner dispose];
            [NSApplication.sharedApplication terminate:nil];
        }];
    }
}
@end
static EditorDelegate *controller;
int main(int argc,const char **argv) {
    @autoreleasepool {
        NSApplication *app=NSApplication.sharedApplication;
        app.delegate=controller=[EditorDelegate new];
        [app run];
    }
    return 0;
}
