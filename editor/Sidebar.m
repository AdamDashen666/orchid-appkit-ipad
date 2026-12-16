// Built once against macOS AppKit. Uses a view-based outline on both platforms.
#import "Sidebar.h"
#import "FileIndex.h"

@interface OrchidFileCell : NSTableCellView
@end
@implementation OrchidFileCell
- (BOOL)isFlipped {return YES;}
- (void)layout {
    [super layout];
    CGFloat w=self.bounds.size.width,h=self.bounds.size.height;
    self.imageView.frame=NSMakeRect(0,(h-18)/2,18,18);
    self.textField.frame=NSMakeRect(24,(h-24)/2,MAX(8,w-30),24);
}
@end

@interface OrchidSidebar () <NSOutlineViewDataSource,NSOutlineViewDelegate>
@property(strong) NSOutlineView *outline;
@property(strong) NSScrollView *scroll;
@property(strong) NSSearchField *filter;
@property(strong) NSTextField *empty;
@property(strong) NSButton *clear;
@property(strong) OrchidFileIndex *index;
@property(copy) NSArray<NSString *> *paths;
@property(copy) NSString *active;
@property BOOL adjusting;
@end

@implementation OrchidSidebar
- (BOOL)isFlipped {return YES;}
- (instancetype)initWithFrame:(NSRect)frame {
    if (!(self=[super initWithFrame:frame]))return nil;
    _filter=[[NSSearchField alloc] initWithFrame:NSZeroRect];
    _filter.placeholderString=@"按文件名或路径筛选";
    _filter.target=self;
    _filter.action=@selector(query:);
    [self addSubview:_filter];
    _clear=[NSButton buttonWithTitle:@"全部" target:self action:@selector(clearFilter:)];
    _clear.identifier=@"all-files";
    [self addSubview:_clear];
    _scroll=[[NSScrollView alloc] initWithFrame:NSZeroRect];
    _scroll.hasVerticalScroller=YES;
    [self addSubview:_scroll];
    _outline=[[NSOutlineView alloc] initWithFrame:NSMakeRect(0,0,220,420)];
    NSTableColumn *column=[[NSTableColumn alloc] initWithIdentifier:@"local-file"];
    column.width=202;
    [_outline addTableColumn:column];
    _outline.outlineTableColumn=column;
    _outline.headerView=nil;
    _outline.rowHeight=40;
    _outline.indentationPerLevel=11;
    _outline.dataSource=self;
    _outline.delegate=self;
    _scroll.documentView=_outline;
    _empty=[NSTextField labelWithString:@"没有匹配的文件"];
    _empty.identifier=@"no-matches";
    _empty.hidden=YES;
    [self addSubview:_empty];
    return self;
}
- (void)layout {
    [super layout];
    CGFloat w=self.bounds.size.width,h=self.bounds.size.height;
    BOOL show=self.filter.stringValue.length>0;
    self.clear.hidden=!show;
    self.filter.frame=NSMakeRect(9,0,MAX(1,w-(show?70:18)),36);
    self.clear.frame=NSMakeRect(MAX(1,w-55),0,48,36);
    self.scroll.frame=NSMakeRect(0,46,w,MAX(1,h-46));
    self.outline.outlineTableColumn.width=MAX(10,w-15);
    self.empty.frame=NSMakeRect(15,58,MAX(1,w-23),28);
}
- (void)query:(id)sender { [self rebuild]; }
- (void)clearFilter:(id)sender {
    self.filter.stringValue=@"";
    [self rebuild];
}
- (void)refresh:(NSArray *)files selected:(NSString *)path {
    self.paths=files;
    self.active=path;
    if (self.filter.stringValue.length && path && !self.index.byPath[path]) self.filter.stringValue=@"";
    [self rebuild];
}
- (void)rebuild {
    self.adjusting=YES;
    NSOutlineView *view=self.outline;
    NSString *query=self.filter.stringValue;
    NSMutableArray *open=[NSMutableArray array];
    if (!query.length) {
        for (NSInteger i=0;i<view.numberOfRows;i++) {
            NSDictionary *item=[view itemAtRow:i];
            if (item[@"children"] && [view isItemExpanded:item]) [open addObject:item[@"path"]];
        }
    }
    [view collapseItem:nil collapseChildren:YES];
    self.index=[[OrchidFileIndex alloc] initWithFiles:self.paths query:query];
    [view reloadData];
    if (query.length) [view expandItem:nil expandChildren:YES];
    else {
        for (NSString *p in open) if (self.index.byPath[p][@"children"]) [view expandItem:self.index.byPath[p]];
        for (NSDictionary *parent in [self.index ancestors:self.active]) [view expandItem:parent];
    }
    NSDictionary *active=self.active?self.index.byPath[self.active]:nil;
    NSInteger pos=active?[view rowForItem:active]:-1;
    if (pos>=0) {
        [view selectRowIndexes:[NSIndexSet indexSetWithIndex:pos] byExtendingSelection:NO];
        [view scrollRowToVisible:pos];
    } else if (view.numberOfRows) [view scrollRowToVisible:0];
    self.empty.hidden=self.index.leafCount!=0;
    self.adjusting=NO;
    self.needsLayout=YES;
}
- (NSArray *)children:(NSDictionary *)parent {return parent?parent[@"children"]:self.index.roots;}
- (NSInteger)outlineView:(NSOutlineView *)o numberOfChildrenOfItem:(id)item {return [self children:item].count;}
- (id)outlineView:(NSOutlineView *)o child:(NSInteger)i ofItem:(id)item {return [self children:item][i];}
- (BOOL)outlineView:(NSOutlineView *)o isItemExpandable:(id)item {return [self children:item].count>0;}
- (BOOL)outlineView:(NSOutlineView *)o shouldSelectItem:(NSDictionary *)item {
    return !item[@"children"] && (self.adjusting || !self.canOpen || self.canOpen());
}
- (NSView *)outlineView:(NSOutlineView *)o viewForTableColumn:(NSTableColumn *)c item:(NSDictionary *)item {
    NSString *name=item[@"name"],*ext=name.pathExtension.lowercaseString;
    BOOL dir=item[@"children"]!=nil;
    BOOL project=[ext isEqual:@"xcodeproj"] || [ext isEqual:@"xcworkspace"];
    NSString *symbol=dir?@"folder.fill":([ext isEqual:@"swift"]?@"swift":(project?@"square.stack.3d.up":@"doc.text"));
    OrchidFileCell *row=[[OrchidFileCell alloc] initWithFrame:NSMakeRect(0,0,186,40)];
    row.identifier=[@"file:" stringByAppendingString:item[@"path"]];
    NSImageView *icon=[[NSImageView alloc] initWithFrame:NSMakeRect(0,10,18,18)];
    icon.image=[NSImage imageWithSystemSymbolName:symbol accessibilityDescription:nil];
    [row addSubview:icon]; row.imageView=icon;
    NSTextField *label=[NSTextField labelWithString:name];
    label.font=(dir||project)?[NSFont boldSystemFontOfSize:13]:[NSFont systemFontOfSize:14];
    label.textColor=project?NSColor.systemIndigoColor:NSColor.labelColor;
    label.frame=NSMakeRect(24,8,150,24);
    [row addSubview:label]; row.textField=label;
    return row;
}
- (void)outlineViewSelectionDidChange:(NSNotification *)note {
    if (self.adjusting || self.outline.selectedRow<0) return;
    NSDictionary *selected=[self.outline itemAtRow:self.outline.selectedRow];
    if (!selected || selected[@"children"] || !self.openPath) return;
    self.openPath(selected[@"path"]);
}
- (BOOL)selfTest {
    NSArray *files=self.paths;
    NSString *previous=self.active;
    if (!files.count || ![files containsObject:@"Sample/main.swift"]) return NO;
    self.filter.stringValue=@"main.swift";
    [self query:nil];
    NSDictionary *main=self.index.byPath[@"Sample/main.swift"];
    BOOL ok=main && [self.outline rowForItem:main]>=0 && !self.index.byPath[@"Check.swift"];
    self.filter.stringValue=@"nonexistent-837a";
    [self query:nil];
    ok=ok && !self.empty.hidden && !self.outline.numberOfRows;
    [self clearFilter:nil];
    [self refresh:files selected:@"Sample/main.swift"];
    ok=ok && [self.outline itemAtRow:self.outline.selectedRow]==self.index.byPath[@"Sample/main.swift"];
    [self refresh:files selected:previous];
    if (ok) NSLog(@"SIDEBAR_APPKIT_PASS query, empty, reset and nested selection");
    return ok;
}
@end
