// A stock AppKit client, compiled only for macOS. No iOS code or SDK imports here.
#import <AppKit/AppKit.h>
#import "../editor/Project.h"
static void expect(BOOL ok,NSString *step) {
    if (!ok) { NSLog(@"NAV_FAIL %@",step); exit(15); }
}
#ifdef ORCHID_RICH
#import "RichText.h"
#endif
#ifdef ORCHID_BINDINGS
#import "Inspector.h"
#endif
@interface BrowserPane : NSView
@property(weak) NSView *flexible;
@property CGFloat top;
@end
@implementation BrowserPane
- (BOOL)isFlipped {return YES;}
- (void)layout {
    [super layout];
    if (!self.flexible) return;
    CGFloat inset=self.top<135?10:0;
    self.flexible.frame=NSMakeRect(inset,self.top,MAX(1,self.bounds.size.width-2*inset),MAX(1,self.bounds.size.height-self.top));
}
@end
@interface FileBrowser : NSObject <NSApplicationDelegate,NSOutlineViewDelegate,NSOutlineViewDataSource>
@property(strong) NSWindow *window;
@property(strong) NSOutlineView *tree;
@property(strong) NSTextField *title,*breadcrumb,*length;
@property(strong) NSTextView *code;
@property(copy) NSString *root;
@property(copy) NSArray *nodes;
@property NSInteger expandedCount;
#ifdef ORCHID_BINDINGS
@property(strong) StudioInspector *inspector;
#endif
#ifdef ORCHID_RICH
@property(strong) StudioChange *change;
#endif
@end
@implementation FileBrowser
- (NSArray *)children:(NSDictionary *)node { return node?node[@"children"]:self.nodes; }
- (NSInteger)outlineView:(NSOutlineView *)o numberOfChildrenOfItem:(id)item {return [self children:item].count;}
- (id)outlineView:(NSOutlineView *)o child:(NSInteger)i ofItem:(id)item {return [self children:item][i];}
- (BOOL)outlineView:(NSOutlineView *)o isItemExpandable:(id)item {return [self children:item].count>0;}
- (NSView *)outlineView:(NSOutlineView *)o viewForTableColumn:(NSTableColumn *)column item:(NSDictionary *)item {
    NSTableCellView *row=[[NSTableCellView alloc] initWithFrame:NSMakeRect(0,0,187,44)];
    BOOL folder=item[@"children"]!=nil;
    NSImageView *icon=[[NSImageView alloc] initWithFrame:NSMakeRect(1,10,22,23)];
    icon.image=[NSImage imageWithSystemSymbolName:folder?@"folder.fill":[item[@"name"] hasSuffix:@".swift"]?@"swift":@"doc.text" accessibilityDescription:nil];
    [row addSubview:icon];
    row.imageView=icon;
    NSTextField *name=[NSTextField labelWithString:item[@"name"]];
    name.font=folder?[NSFont boldSystemFontOfSize:16]:[NSFont systemFontOfSize:15];
    name.textColor=[NSColor labelColor];
    name.frame=NSMakeRect(32,3,154,38);
    [row addSubview:name];
    row.textField=name;
    return row;
}
- (void)willExpand:(NSNotification *)n {
    if (n.object==self.tree) self.expandedCount++;
}
#ifdef ORCHID_BINDINGS
- (void)visibleSources:(NSArray<NSString *> *)paths {
    NSMutableArray *source=[NSMutableArray array],*support=[NSMutableArray array];
    for (NSString *path in paths) {
        NSMutableArray *items=[path hasPrefix:@"Sources/Support/"]?support:source;
        [items addObject:@{@"name":path.lastPathComponent,@"path":path}];
    }
    NSDictionary *group=@{@"name":@"Support",@"children":support};
    if (support.count) [source addObject:group];
    NSDictionary *folder=@{@"name":@"Sources",@"children":source};
    for (NSDictionary *old in self.nodes) {
        for (NSDictionary *child in old[@"children"]) if (child[@"children"]) [self.tree collapseItem:child];
        [self.tree collapseItem:old];
    }
    self.nodes=@[folder];
    [self.tree reloadData];
    [self.tree expandItem:folder];
    if (support.count) [self.tree expandItem:group];
    expect(self.tree.numberOfRows==1+paths.count+(support.count?1:0),@"filtered rows");
    NSInteger first=source.count>1?1:2;
    [self.tree selectRowIndexes:[NSIndexSet indexSetWithIndex:first] byExtendingSelection:NO];
    expect([self.title.stringValue isEqual:first==1?@"Water.swift":@"Controls.m"],@"first filtered file");
}
#endif
- (void)outlineViewSelectionDidChange:(NSNotification *)n {
    NSDictionary *selected=[self.tree itemAtRow:self.tree.selectedRow];
    NSString *path=selected[@"path"];
    if (!path) return;
    NSString *text=[NSString stringWithContentsOfFile:[self.root stringByAppendingPathComponent:path] encoding:NSUTF8StringEncoding error:NULL];
    expect(text.length>0,@"file");
    self.title.stringValue=path.lastPathComponent;
    self.breadcrumb.stringValue=[@"Pulse  /  " stringByAppendingString:[path.stringByDeletingLastPathComponent stringByReplacingOccurrencesOfString:@"/" withString:@"  /  "]];
    self.code.string=text;
    [self.code setSelectedRange:NSMakeRange(0,0)];
    [self.code scrollRangeToVisible:NSMakeRange(0,0)];
    NSString *stats=[NSString stringWithFormat:@"%lu lines    ·    %lu bytes    ·    UTF-8",
           (unsigned long)[text componentsSeparatedByString:@"\n"].count,(unsigned long)[text lengthOfBytesUsingEncoding:NSUTF8StringEncoding]];
    self.length.stringValue=stats;
#ifdef ORCHID_RICH
    [self.change present:path];
#endif
    NSLog(@"NAV_SELECTED %@ %@",path,stats);
}
- (void)measureText {
    NSMutableParagraphStyle *para=[NSMutableParagraphStyle new];
    para.lineSpacing=4;
    NSDictionary *attrs=@{NSFontAttributeName:[NSFont monospacedSystemFontOfSize:16 weight:NSFontWeightMedium],
         NSForegroundColorAttributeName:NSColor.systemTealColor, NSParagraphStyleAttributeName:para};
    NSTextStorage *storage=[[NSTextStorage alloc] initWithString:@"func advance(_ x: Int) -> Int {\n    x + 1\n}\n" attributes:attrs];
    NSLayoutManager *layout=[NSLayoutManager new];
    NSTextContainer *container=[[NSTextContainer alloc] initWithSize:NSMakeSize(430,320)];
    [storage addLayoutManager:layout];
    [layout addTextContainer:container];
    [layout ensureLayoutForTextContainer:container];
    NSRect used=[layout usedRectForTextContainer:container];
    NSRange before=[layout glyphRangeForTextContainer:container];
    expect(used.size.width>100 && used.size.height>32 && before.length>20,@"layout");
    [storage beginEditing];
    [storage replaceCharactersInRange:NSMakeRange(0,4) withString:@"public func"];
    [storage endEditing];
    [layout ensureLayoutForTextContainer:container];
    NSRange after=[layout glyphRangeForTextContainer:container];
    expect(after.length>before.length && [storage.string hasPrefix:@"public func"],@"edit");
    NSLog(@"NAV_TEXTKIT_PASS %.1f x %.1f · glyphs %lu -> %lu",used.size.width,used.size.height,(unsigned long)before.length,(unsigned long)after.length);
}
- (NSTextField *)label:(NSString *)s at:(NSRect)box size:(CGFloat)pt strong:(BOOL)strong parent:(NSView *)parent {
    NSTextField *f=[NSTextField labelWithString:s];
    f.frame=box;
    f.font=strong?[NSFont boldSystemFontOfSize:pt]:[NSFont systemFontOfSize:pt];
    f.textColor=strong?NSColor.labelColor:NSColor.secondaryLabelColor;
    [parent addSubview:f];
    return f;
}
- (void)applicationDidFinishLaunching:(NSNotification *)n {
    BOOL mac=[NSProcessInfo.processInfo.arguments containsObject:@"--mac-test"];
    self.root=mac?[NSProcessInfo.processInfo.arguments.lastObject stringByStandardizingPath]:
        [NSBundle.mainBundle.resourcePath stringByAppendingPathComponent:@"Pulse"];
    NSData *fixture=[NSData dataWithContentsOfFile:[self.root stringByAppendingPathComponent:@"Pulse.xcodeproj/project.pbxproj"]];
    OrchidProject *project=[OrchidProject parse:fixture directory:self.root];
    expect(project && !project.note && project.native && project.paths.count==4,@"synchronized Xcode project");
    NSMutableArray *root=[NSMutableArray array],*support=[NSMutableArray array];
    for (NSString *path in project.paths) {
        expect(![path.lastPathComponent isEqual:@"Excluded.swift"],@"exclusion");
        [([path hasPrefix:@"Sources/Support/"]?support:root) addObject:@{@"name":path.lastPathComponent,@"path":path}];
    }
    expect(support.count==3 && root.count==1,@"hierarchy");
    NSDictionary *group=@{@"name":@"Support",@"children":support};
    [root addObject:group];
    NSDictionary *top=@{@"name":@"Sources",@"children":root};
    self.nodes=@[top];
    [self measureText];
    self.window=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,880,716) styleMask:NSWindowStyleMaskTitled|NSWindowStyleMaskClosable|NSWindowStyleMaskResizable backing:NSBackingStoreBuffered defer:NO];
    self.window.title=@"Studio Navigator";
    NSSplitView *split=[[NSSplitView alloc] initWithFrame:NSMakeRect(0,0,880,716)];
    split.vertical=YES;
    BrowserPane *rail=[[BrowserPane alloc] initWithFrame:NSMakeRect(0,0,266,716)];
    BrowserPane *editor=[[BrowserPane alloc] initWithFrame:NSMakeRect(0,0,613,716)];
    [split addArrangedSubview:rail];
    [split addArrangedSubview:editor];
    self.window.contentView=split;
    [split setPosition:266 ofDividerAtIndex:0];
    NSTextField *brand=[self label:@"Pulse" at:NSMakeRect(22,23,212,44) size:28 strong:YES parent:rail];
    brand.textColor=NSColor.systemIndigoColor;
#ifdef ORCHID_BINDINGS
    self.inspector=[StudioInspector new];
    [self.inspector attach:rail paths:project.paths];
    __weak FileBrowser *owner=self;
    self.inspector.apply=^(NSArray *files){ [owner visibleSources:files]; };
#else
    [self label:@"iPad   /   4 source files" at:NSMakeRect(23,66,225,26) size:14 strong:NO parent:rail];
#endif
    NSOutlineView *tree=[[NSOutlineView alloc] initWithFrame:NSMakeRect(12,119,248,530)];
    self.tree=tree;
    NSTableColumn *column=[[NSTableColumn alloc] initWithIdentifier:@"source"];
    column.width=246;
    [tree addTableColumn:column];
    tree.outlineTableColumn=column;
    tree.headerView=nil;
    tree.rowHeight=46;
    tree.indentationPerLevel=13;
    tree.dataSource=self;
    tree.delegate=self;
    [rail addSubview:tree];
    rail.flexible=tree;
    rail.top=119;
#ifdef ORCHID_BINDINGS
    rail.top=158;
#endif
    self.breadcrumb=[self label:@"" at:NSMakeRect(22,23,460,29) size:14 strong:NO parent:editor];
    self.title=[self label:@"" at:NSMakeRect(22,53,465,44) size:26 strong:YES parent:editor];
    self.length=[self label:@"" at:NSMakeRect(22,100,476,28) size:14 strong:NO parent:editor];
    self.code=[[NSTextView alloc] initWithFrame:NSMakeRect(0,148,534,528)];
    self.code.editable=NO;
    [editor addSubview:self.code];
    editor.flexible=self.code;
    editor.top=148;
#ifdef ORCHID_RICH
    [self.length setIdentifier:@"change-status"];
    self.change=[StudioChange new];
    self.change.status=self.length;
    self.change.view=self.code;
    [self.change attach:editor];
    editor.top=188;
    [self.code setFrame:NSMakeRect(0,188,534,490)];
    richMeasurement();
#endif
    [rail setNeedsLayout:YES];
    [editor setNeedsLayout:YES];
    [self.window makeKeyAndOrderFront:nil];
    [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(willExpand:) name:NSOutlineViewItemDidExpandNotification object:tree];
    [tree reloadData];
    [tree expandItem:top];
    [tree expandItem:group];
    expect(tree.numberOfRows==6 && self.expandedCount==2,@"expand");
    [tree selectRowIndexes:[NSIndexSet indexSetWithIndex:3] byExtendingSelection:NO];
    expect([self.title.stringValue isEqual:@"Canvas.swift"],@"nested selection");
    [tree collapseItem:group];
    expect(tree.numberOfRows==3,@"collapse");
    [tree expandItem:group];
    [tree selectRowIndexes:[NSIndexSet indexSetWithIndex:1] byExtendingSelection:NO];
    expect([self.title.stringValue isEqual:@"Water.swift"],@"root selection");
#ifdef ORCHID_RICH
    [self.change selfTest];
#endif
    NSLog(@"NAV_OUTLINE_PASS rows=%ld notifications=%ld file=%@",(long)tree.numberOfRows,(long)self.expandedCount,self.title.stringValue);
#ifdef ORCHID_BINDINGS
    [self.inspector selfTest];
#endif
    if (mac) [NSApp terminate:nil];
}
@end
int main(int argc,const char *argv[]) {
    @autoreleasepool {
        FileBrowser * __attribute__((objc_precise_lifetime)) app=[FileBrowser new];
        NSApplication.sharedApplication.delegate=app;
        [NSApp run];
    }
    return 0;
}
