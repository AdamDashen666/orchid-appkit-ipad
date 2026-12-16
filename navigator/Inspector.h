// Compile this source against AppKit. The exact same client also runs above UIKit.
@interface StudioSegments : NSSegmentedControl
@end
@implementation StudioSegments
@end

@interface StudioFilterModel : NSObject
@property(copy) NSString *summary,*actionName;
@property BOOL allowed,concealed;
@end
@implementation StudioFilterModel
@end
@interface StudioInspector : NSObject
@property(strong) StudioFilterModel *model;
@property(strong) StudioSegments *segments;
@property(strong) NSArrayController *controller;
@property(strong) NSTextField *label;
@property(strong) NSButton *reset;
@property(copy) void (^apply)(NSArray *);
@property NSInteger changes;
@end
@implementation StudioInspector
- (void)attach:(NSView *)pane paths:(NSArray *)paths {
    self.model=[StudioFilterModel new];
    self.model.actionName=@"还原";
    self.model.allowed=NO;
    self.model.concealed=NO;
    NSTextField *label=[NSTextField labelWithString:@" "];
    self.label=label;
    label.identifier=@"filter-status";
    label.frame=NSMakeRect(22,62,164,32);
    label.font=[NSFont systemFontOfSize:14];
    label.textColor=NSColor.secondaryLabelColor;
    [pane addSubview:label];
    NSButton *b=[NSButton buttonWithTitle:@" " target:self action:@selector(reset:)];
    b.frame=NSMakeRect(186,60,61,34);
    b.identifier=@"filter-reset";
    [pane addSubview:b];
    self.reset=b;
    [label bind:NSValueBinding toObject:self.model withKeyPath:@"summary" options:@{NSNullPlaceholderBindingOption:@"尚未筛选"}];
    [b bind:NSTitleBinding toObject:self.model withKeyPath:@"actionName" options:nil];
    [b bind:NSEnabledBinding toObject:self.model withKeyPath:@"allowed" options:nil];
    [b bind:NSHiddenBinding toObject:self.model withKeyPath:@"concealed" options:nil];
    NSDictionary *info=[label infoForBinding:NSValueBinding];
    expect(info[NSObservedObjectKey]==self.model && [info[NSObservedKeyPathKey] isEqual:@"summary"] &&
           [info[NSOptionsKey][NSNullPlaceholderBindingOption] isEqual:@"尚未筛选"],@"binding info");
    self.model.summary=@"Binding test";
    expect([label.stringValue isEqual:@"Binding test"] && !b.enabled,@"observed value");
    [label unbind:NSValueBinding];
    self.model.summary=@"Temporary";
    expect([label.stringValue isEqual:@"Binding test"] && ![label infoForBinding:NSValueBinding],@"removed observation");
    [label bind:NSValueBinding toObject:self.model withKeyPath:@"summary" options:nil];
    expect([label.stringValue isEqual:@"Temporary"],@"restored observation");
    self.model.allowed=YES;self.model.concealed=YES;self.model.actionName=@"清除";
    expect(b.enabled && b.hidden && [b.title isEqual:@"清除"],@"bound control");
    self.model.concealed=NO;
    self.model.allowed=NO;
    self.model.actionName=@"还原";
    self.controller=[[NSArrayController alloc] initWithContent:paths];
    self.controller.avoidsEmptySelection=NO;
    self.controller.sortDescriptors=@[[NSSortDescriptor sortDescriptorWithKey:@"lastPathComponent" ascending:YES selector:@selector(compare:)]];
    [self.controller rearrangeObjects];
    expect([self.controller.arrangedObjects count]==4,@"array controller source list");
    [self.controller setSelectionIndex:1];
    expect([self.controller.selectedObjects.firstObject hasSuffix:@"Controls.m"],@"selection after sort");
    StudioSegments *s=[[StudioSegments alloc] initWithFrame:NSMakeRect(16,106,234,36)];
    self.segments=s;
    s.segmentCount=3;
    [s setLabel:@"全部" forSegment:0];[s setLabel:@"Swift" forSegment:1];[s setLabel:@"C / ObjC" forSegment:2];
    s.target=self;s.action=@selector(filter:);s.selectedSegment=0;
    [pane addSubview:s];
    expect(s.segmentCount==3 && [[s labelForSegment:2] isEqual:@"C / ObjC"],@"segment labels");
    self.model.summary=@"全部  ·  4 个文件";
    NSLog(@"BINDING_INSPECTOR_PASS value title hidden enabled observe detach rebind sorted selection");
}
- (void)filter:(NSSegmentedControl *)sender {
    NSInteger index=sender.selectedSegment;
    if (index<0 || index>2) return;
    self.controller.filterPredicate=index==0?nil:[NSPredicate predicateWithBlock:^BOOL(NSString *name,NSDictionary *vars){
        BOOL swift=[name.pathExtension isEqual:@"swift"];
        return index==1?swift:!swift;
    }];
    [self.controller rearrangeObjects];
    NSArray *files=[self.controller.arrangedObjects copy];
    expect(files.count==(index==0?4:2),@"filter count");
    self.model.summary=[NSString stringWithFormat:@"%@  ·  %lu 个文件",[sender labelForSegment:index],(unsigned long)files.count];
    self.model.allowed=index!=0;
    expect([self.label.stringValue isEqual:self.model.summary] && self.reset.enabled==self.model.allowed,@"live filter");
    if (self.apply) self.apply(files);
    self.changes++;
    NSLog(@"BOUND_FILTER %ld %lu %@",(long)index,(unsigned long)files.count,[files componentsJoinedByString:@" "]);
}
- (void)reset:(id)sender {
    self.segments.selectedSegment=0;
    [self filter:self.segments];
}
- (void)selfTest {
    self.segments.selectedSegment=1;
    [self filter:self.segments];
    self.segments.selectedSegment=2;
    [self filter:self.segments];
    [self reset:nil];
    expect(self.changes==3,@"filter sequences");
    NSLog(@"BINDING_FILTER_PASS 2 2 4");
}
@end
