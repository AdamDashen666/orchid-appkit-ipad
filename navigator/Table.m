// A view-based, single-column subset for outline sources. Cells remain real NSView
// adapters and use the client's data source, delegate and painted UIKit controls.
NSString *const NSOutlineViewItemDidExpandNotification=@"NSOutlineViewItemDidExpandNotification";
NSString *const NSOutlineViewItemDidCollapseNotification=@"NSOutlineViewItemDidCollapseNotification";
NSString *const NSOutlineViewSelectionDidChangeNotification=@"NSOutlineViewSelectionDidChangeNotification";
// macOS uses different exported weight names. Read the installed UIKit values
// instead of assuming the numeric constants are fixed between OS versions.
CGFloat NSFontWeightRegular,NSFontWeightLight,NSFontWeightMedium,NSFontWeightSemibold,NSFontWeightBold;
__attribute__((constructor)) static void StudioWeights(void) {
    NSFontWeightRegular=UIFontWeightRegular;
    NSFontWeightLight=UIFontWeightLight;
    NSFontWeightMedium=UIFontWeightMedium;
    NSFontWeightSemibold=UIFontWeightSemibold;
    NSFontWeightBold=UIFontWeightBold;
}
@implementation StudioColor (TextKit)
+ (UIColor *)systemTealColor {return UIColor.systemTealColor;}
@end
@implementation StudioFont (TextKit)
+ (UIFont *)monospacedSystemFontOfSize:(CGFloat)size weight:(CGFloat)w {
    return [UIFont monospacedSystemFontOfSize:size weight:w];
}
@end
@interface StudioImage : NSObject
@property(strong) UIImage *image;
@end
@implementation StudioImage
+ (instancetype)imageWithSystemSymbolName:(NSString *)symbol accessibilityDescription:(NSString *)alt {
    StudioImage *result=[self new];
    result.image=[UIImage systemImageNamed:symbol];
    return result.image?result:nil;
}
@end
@interface NSImageView : NSView
@property(strong) UIImageView *picture;
@property(nonatomic,strong) StudioImage *image;
@end
@implementation NSImageView
- (instancetype)initWithFrame:(CGRect)rect {
    if ((self=[super initWithFrame:rect])) {
        _picture=[UIImageView new];
        _picture.contentMode=UIViewContentModeScaleAspectFit;
        _picture.tintColor=rgb(0x6654C4);
        [self.hostView addSubview:_picture];
    }
    return self;
}
- (void)setImage:(StudioImage *)v { _image=v; _picture.image=v.image; }
- (void)layout { _picture.frame=self.hostView.bounds; }
@end
@interface NSTableColumn : NSObject
@property(copy) NSString *identifier;
@property CGFloat width;
@end
@implementation NSTableColumn
- (instancetype)initWithIdentifier:(NSString *)identifier {
    if ((self=[super init])) _identifier=identifier.copy;
    return self;
}
@end
@interface NSTableCellView : NSView
@property(weak) NSTextField *textField;
@property(weak) NSImageView *imageView;
@end
@implementation NSTableCellView
@end
@interface NSTableView : NSControl
@property(strong) NSTableColumn *column;
@property(strong) NSView *headerView;
@property CGFloat rowHeight;
@property NSInteger selectedRow;
@end
@implementation NSTableView
- (instancetype)initWithFrame:(CGRect)r {
    if ((self=[super initWithFrame:r])) { _rowHeight=44; _selectedRow=-1; }
    return self;
}
- (void)addTableColumn:(NSTableColumn *)c { self.column=c; }
@end
@class NSOutlineView;
@protocol StudioOutline <NSObject>
- (NSInteger)outlineView:(NSOutlineView *)o numberOfChildrenOfItem:(id)item;
- (id)outlineView:(NSOutlineView *)o child:(NSInteger)i ofItem:(id)item;
- (BOOL)outlineView:(NSOutlineView *)o isItemExpandable:(id)item;
- (NSTableCellView *)outlineView:(NSOutlineView *)o viewForTableColumn:(NSTableColumn *)column item:(id)item;
- (void)outlineViewSelectionDidChange:(NSNotification *)note;
@optional
- (BOOL)outlineView:(NSOutlineView *)o shouldSelectItem:(id)item;
@end
@interface StudioRow : UITableViewCell
@property(strong) NSTableCellView *client;
@property NSInteger level;
@property CGFloat indent;
@property(strong) UIImageView *disclosure;
@end
@implementation StudioRow
- (void)layoutSubviews {
    [super layoutSubviews];
    CGFloat start=7+self.level*self.indent;
    self.disclosure.frame=CGRectMake(start,(self.bounds.size.height-14)/2,12,14);
    self.client.frame=CGRectMake(start+20,0,MAX(1,self.contentView.bounds.size.width-start-20),self.bounds.size.height);
}
@end
@interface NSOutlineView : NSTableView <UITableViewDelegate,UITableViewDataSource>
@property(weak) id<StudioOutline> dataSource,delegate;
@property(strong) NSTableColumn *outlineTableColumn;
@property CGFloat indentationPerLevel;
@property(strong) NSHashTable *expanded;
@property(strong) NSMutableArray *entries,*depth;
@property(strong) UITableView *table;
@end
@implementation NSOutlineView
- (instancetype)initWithFrame:(CGRect)r {
    if ((self=[super initWithFrame:r])) {
        _expanded=[NSHashTable hashTableWithOptions:NSPointerFunctionsObjectPointerPersonality|NSPointerFunctionsStrongMemory];
        _table=[[UITableView alloc] initWithFrame:self.bounds style:UITableViewStylePlain];
        _table.backgroundColor=UIColor.clearColor;
        _table.separatorStyle=UITableViewCellSeparatorStyleNone;
        _table.delegate=self;
        _table.dataSource=self;
        _table.accessibilityIdentifier=@"project-tree";
        [self.hostView addSubview:_table];
    }
    return self;
}
- (void)layout { self.table.frame=self.bounds; }
- (void)collect:(id)item level:(NSInteger)level {
    if (level>24) return;
    NSInteger count=[self.dataSource outlineView:self numberOfChildrenOfItem:item];
    for (NSInteger i=0;i<count && self.entries.count<2100;i++) {
        id child=[self.dataSource outlineView:self child:i ofItem:item];
        if (!child) continue;
        [self.entries addObject:child];
        [self.depth addObject:@(level)];
        if ([self.expanded containsObject:child]) [self collect:child level:level+1];
    }
}
- (void)reloadData {
    id active=[self itemAtRow:self.selectedRow];
    self.entries=[NSMutableArray array]; self.depth=[NSMutableArray array];
    [self collect:nil level:0];
    [self.table reloadData];
    self.selectedRow=[self rowForItem:active];
    if (self.selectedRow>=0) [self.table selectRowAtIndexPath:[NSIndexPath indexPathForRow:self.selectedRow inSection:0] animated:NO scrollPosition:UITableViewScrollPositionNone];
}
- (NSInteger)numberOfRows { return self.entries.count; }
- (NSInteger)rowForItem:(id)item {
    if (!item) return -1;
    NSUInteger row=[self.entries indexOfObjectIdenticalTo:item];
    return row==NSNotFound?-1:(NSInteger)row;
}
- (id)itemAtRow:(NSInteger)row { return (row>=0 && row<self.entries.count)?self.entries[row]:nil; }
- (BOOL)isItemExpanded:(id)item {return [self.expanded containsObject:item];}
- (void)expandItem:(id)item {
    if (!item || [self isItemExpanded:item] || ![self.dataSource outlineView:self isItemExpandable:item]) return;
    [self.expanded addObject:item];
    [self reloadData];
    [NSNotificationCenter.defaultCenter postNotificationName:NSOutlineViewItemDidExpandNotification object:self userInfo:@{@"NSObject":item}];
}
- (void)collapseItem:(id)item {
    if (![self isItemExpanded:item]) return;
    [self.expanded removeObject:item];
    [self reloadData];
    [NSNotificationCenter.defaultCenter postNotificationName:NSOutlineViewItemDidCollapseNotification object:self userInfo:@{@"NSObject":item}];
}
- (void)visit:(id)item expanding:(BOOL)expand level:(NSInteger)level {
    if (level>7 || self.expanded.count>2100) return;
    if (item) {
        if (![self.dataSource outlineView:self isItemExpandable:item]) return;
        if (expand) [self.expanded addObject:item]; else [self.expanded removeObject:item];
    }
    NSInteger count=[self.dataSource outlineView:self numberOfChildrenOfItem:item];
    for (NSInteger i=0;i<count && i<300;i++) {
        id next=[self.dataSource outlineView:self child:i ofItem:item];
        if (next) [self visit:next expanding:expand level:level+1];
    }
}
- (void)expandItem:(id)item expandChildren:(BOOL)children {
    if (!children) { [self expandItem:item];return; }
    [self visit:item expanding:YES level:0];
    [self reloadData];
}
- (void)collapseItem:(id)item collapseChildren:(BOOL)children {
    if (!children) { [self collapseItem:item];return; }
    if (item) [self visit:item expanding:NO level:0]; else [self.expanded removeAllObjects];
    [self reloadData];
}
- (void)scrollRowToVisible:(NSInteger)row {
    if (![self itemAtRow:row]) return;
    [self.table scrollToRowAtIndexPath:[NSIndexPath indexPathForRow:row inSection:0] atScrollPosition:UITableViewScrollPositionNone animated:NO];
}
- (void)selectRowIndexes:(NSIndexSet *)selected byExtendingSelection:(BOOL)extend {
    NSInteger index=selected.firstIndex;
    if (![self itemAtRow:index]) return;
    self.selectedRow=index;
    [self.table selectRowAtIndexPath:[NSIndexPath indexPathForRow:index inSection:0] animated:NO scrollPosition:UITableViewScrollPositionNone];
    NSNotification *n=[NSNotification notificationWithName:NSOutlineViewSelectionDidChangeNotification object:self];
    [NSNotificationCenter.defaultCenter postNotification:n];
    if ([self.delegate respondsToSelector:@selector(outlineViewSelectionDidChange:)]) [self.delegate outlineViewSelectionDidChange:n];
}
- (NSInteger)tableView:(UITableView *)table numberOfRowsInSection:(NSInteger)section {return self.entries.count;}
- (CGFloat)tableView:(UITableView *)t heightForRowAtIndexPath:(NSIndexPath *)p {return self.rowHeight;}
- (UITableViewCell *)tableView:(UITableView *)table cellForRowAtIndexPath:(NSIndexPath *)index {
    id item=[self itemAtRow:index.row];
    StudioRow *row=[[StudioRow alloc] initWithStyle:UITableViewCellStyleDefault reuseIdentifier:nil];
    row.backgroundColor=UIColor.clearColor;
    UIView *selected=[UIView new];
    selected.backgroundColor=rgb(0xE0DDFB); selected.layer.cornerRadius=10;
    row.selectedBackgroundView=selected;
    row.client=[self.delegate outlineView:self viewForTableColumn:self.outlineTableColumn item:item];
    row.client.hostView.userInteractionEnabled=NO;
    [row.contentView addSubview:row.client.hostView];
    row.isAccessibilityElement=YES;
    row.accessibilityLabel=row.client.textField.stringValue;
    row.accessibilityIdentifier=row.client.identifier ?: row.client.textField.stringValue;
    if ([row.client.identifier hasPrefix:@"file:"]) {
        row.client.hostView.clipsToBounds=YES;
        row.client.textField.label.lineBreakMode=NSLineBreakByTruncatingMiddle;
    }
    row.level=[self.depth[index.row] integerValue];
    row.indent=self.indentationPerLevel;
    if ([self.dataSource outlineView:self isItemExpandable:item]) {
        BOOL open=[self isItemExpanded:item];
        row.accessibilityValue=open?@"Expanded":@"Collapsed";
        row.disclosure=[[UIImageView alloc] initWithImage:[UIImage systemImageNamed:open?@"chevron.down":@"chevron.right"]];
        row.disclosure.tintColor=rgb(0x6A7086);
        row.disclosure.contentMode=UIViewContentModeScaleAspectFit;
        [row.contentView addSubview:row.disclosure];
    }
    return row;
}
- (void)tableView:(UITableView *)table didSelectRowAtIndexPath:(NSIndexPath *)index {
    id item=[self itemAtRow:index.row];
    if ([self.dataSource outlineView:self isItemExpandable:item]) {
        if ([self isItemExpanded:item]) [self collapseItem:item]; else [self expandItem:item];
    } else {
        if ([self.delegate respondsToSelector:@selector(outlineView:shouldSelectItem:)] &&
            ![self.delegate outlineView:self shouldSelectItem:item]) {
            [table deselectRowAtIndexPath:index animated:NO];
            if (self.selectedRow>=0 && [self itemAtRow:self.selectedRow])
                [table selectRowAtIndexPath:[NSIndexPath indexPathForRow:self.selectedRow inSection:0] animated:NO scrollPosition:UITableViewScrollPositionNone];
            return;
        }
        if ([self.delegate respondsToSelector:@selector(outlineView:shouldSelectItem:)]) [table.window endEditing:YES];
        [self selectRowIndexes:[NSIndexSet indexSetWithIndex:index.row] byExtendingSelection:NO];
    }
}
@end
