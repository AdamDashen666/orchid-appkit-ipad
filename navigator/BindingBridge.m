// In-process Cocoa Bindings subset. Only display bindings driven by a native,
// trusted model on the UI thread. No archived classes or project scripts are run.
#import <objc/runtime.h>
NSString *const NSValueBinding=@"value";
NSString *const NSEnabledBinding=@"enabled";
NSString *const NSHiddenBinding=@"hidden";
NSString *const NSTitleBinding=@"title";
NSString *const NSObservedObjectKey=@"NSObservedObject";
NSString *const NSObservedKeyPathKey=@"NSObservedKeyPath";
NSString *const NSOptionsKey=@"NSOptions";
NSString *const NSNullPlaceholderBindingOption=@"NSNullPlaceholder";
NSString *const NSApplicationDidBecomeActiveNotification=@"NSApplicationDidBecomeActiveNotification";
NSString *const NSApplicationWillResignActiveNotification=@"NSApplicationWillResignActiveNotification";
NSString *const NSApplicationDidResignActiveNotification=@"NSApplicationDidResignActiveNotification";
NSString *const NSApplicationWillHideNotification=@"NSApplicationWillHideNotification";

@interface NSSegmentedControl : NSControl
@property(strong) UISegmentedControl *segments;
@property(nonatomic) NSInteger selectedSegment;
@end
@implementation NSSegmentedControl
- (instancetype)initWithFrame:(CGRect)rect {
    if ((self=[super initWithFrame:rect])) {
        _segments=[[UISegmentedControl alloc] initWithItems:@[]];
        [_segments addTarget:self action:@selector(changed:) forControlEvents:UIControlEventValueChanged];
        [self.hostView addSubview:_segments];
    }
    return self;
}
- (void)setSegmentCount:(NSInteger)count {
    if (count<0 || count>32) return;
    while (self.segments.numberOfSegments>count) [self.segments removeSegmentAtIndex:self.segments.numberOfSegments-1 animated:NO];
    while (self.segments.numberOfSegments<count) [self.segments insertSegmentWithTitle:@"" atIndex:self.segments.numberOfSegments animated:NO];
}
- (NSInteger)segmentCount {return self.segments.numberOfSegments;}
- (void)setLabel:(NSString *)text forSegment:(NSInteger)i { [self.segments setTitle:text forSegmentAtIndex:i]; }
- (NSString *)labelForSegment:(NSInteger)i {return [self.segments titleForSegmentAtIndex:i]; }
- (void)setSelectedSegment:(NSInteger)i { self.segments.selectedSegmentIndex=i; }
- (NSInteger)selectedSegment {return self.segments.selectedSegmentIndex;}
- (void)changed:(id)sender {fireAction(self.target,self.action,self);}
- (void)layout { self.segments.frame=self.hostView.bounds; }
@end

@implementation NSControl (StudioEnabled)
- (void)setEnabled:(BOOL)enabled {
    self.hostView.userInteractionEnabled=enabled;
    self.hostView.alpha=enabled?1:.48;
    if ([self isKindOfClass:NSButton.class]) ((NSButton *)self).control.enabled=enabled;
    if ([self isKindOfClass:NSSegmentedControl.class]) ((NSSegmentedControl *)self).segments.enabled=enabled;
}
- (BOOL)isEnabled {return self.hostView.userInteractionEnabled;}
@end
@interface StudioObservation : NSObject
@property(weak) NSControl *display;
@property(strong) NSObject *object;
@property(copy) NSString *binding,*key;
@property(copy) NSDictionary *options;
@property BOOL watching;
@end
static char studioContext;
@implementation StudioObservation
- (void)detach {
    if (self.watching) {
        self.watching=NO;
        [self.object removeObserver:self forKeyPath:self.key context:&studioContext];
    }
}
- (void)dealloc { [self detach]; }
- (void)observeValueForKeyPath:(NSString *)key ofObject:(id)obj change:(NSDictionary *)change context:(void *)context {
    if (context!=&studioContext) { [super observeValueForKeyPath:key ofObject:obj change:change context:context];return; }
    id value=change[NSKeyValueChangeNewKey];
    if (!value || value==NSNull.null) value=self.options[NSNullPlaceholderBindingOption] ?: @"";
    NSControl *view=self.display;
    if ([self.binding isEqual:NSValueBinding] && [view isKindOfClass:NSTextField.class])
        ((NSTextField *)view).stringValue=[value description];
    else if ([self.binding isEqual:NSTitleBinding] && [view isKindOfClass:NSButton.class])
        ((NSButton *)view).title=[value description];
    else if ([self.binding isEqual:NSEnabledBinding]) [view setEnabled:[value boolValue]];
    else if ([self.binding isEqual:NSHiddenBinding]) [view setHidden:[value boolValue]];
}
@end
static char studioObservers;
@implementation NSControl (StudioBinding)
- (void)unbind:(NSString *)key {
    NSMutableDictionary *items=objc_getAssociatedObject(self,&studioObservers);
    [(StudioObservation *)items[key] detach];
    [items removeObjectForKey:key];
}
- (void)bind:(NSString *)binding toObject:(id)object withKeyPath:(NSString *)key options:(NSDictionary *)options {
    if (!NSThread.isMainThread || !object || !key.length ||
        ![@[NSValueBinding,NSTitleBinding,NSEnabledBinding,NSHiddenBinding] containsObject:binding]) {
        [NSException raise:NSInvalidArgumentException format:@"Unsupported display binding %@",binding];
    }
    [self unbind:binding];
    NSMutableDictionary *items=objc_getAssociatedObject(self,&studioObservers);
    if (!items) {
        items=[NSMutableDictionary dictionary];
        objc_setAssociatedObject(self,&studioObservers,items,OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    }
    StudioObservation *observer=[StudioObservation new];
    observer.display=self;observer.object=object;observer.key=key;observer.options=options ?: @{};observer.binding=binding;
    items[binding]=observer;
    [object addObserver:observer forKeyPath:key options:NSKeyValueObservingOptionNew|NSKeyValueObservingOptionInitial context:&studioContext];
    observer.watching=YES;
}
- (NSDictionary *)infoForBinding:(NSString *)binding {
    NSDictionary *items=objc_getAssociatedObject(self,&studioObservers);
    StudioObservation *item=items[binding];
    if (!item) return nil;
    return @{NSObservedObjectKey:item.object,NSObservedKeyPathKey:item.key,NSOptionsKey:item.options};
}
@end

// One flat array and one selection. Full NSController editing/commit protocols,
// multiple selection and Core Data integration are deliberately out of scope.
@interface NSArrayController : NSObject
@property(nonatomic,copy) NSArray *content,*arrangedObjects,*sortDescriptors;
@property(nonatomic,copy) NSPredicate *filterPredicate;
@property(nonatomic,readonly) NSUInteger selectionIndex;
@property(nonatomic,copy) NSArray *selectedObjects;
@property(nonatomic) BOOL avoidsEmptySelection;
@end
@implementation NSArrayController
- (instancetype)initWithContent:(id)content {
    if ((self=[super init])) {
        _avoidsEmptySelection=YES;
        _selectedObjects=@[];
        _content=[content copy] ?: @[];
        [self rearrangeObjects];
    }
    return self;
}
- (void)rearrangeObjects {
    id previous=self.selectedObjects.firstObject;
    NSArray *rows=self.content ?: @[];
    if (self.filterPredicate) rows=[rows filteredArrayUsingPredicate:self.filterPredicate];
    if (self.sortDescriptors.count) rows=[rows sortedArrayUsingDescriptors:self.sortDescriptors];
    self.arrangedObjects=rows;
    NSUInteger position=previous?[rows indexOfObjectIdenticalTo:previous]:NSNotFound;
    if (position==NSNotFound && self.avoidsEmptySelection && rows.count) position=0;
    [self setSelectionIndex:position];
}
- (NSUInteger)selectionIndex {
    return self.selectedObjects.count?[self.arrangedObjects indexOfObjectIdenticalTo:self.selectedObjects.firstObject]:NSNotFound;
}
- (BOOL)setSelectionIndex:(NSUInteger)position {
    if (position==NSNotFound) {
        if (self.avoidsEmptySelection && self.arrangedObjects.count) return NO;
        self.selectedObjects=@[];return YES;
    }
    if (position>=self.arrangedObjects.count) return NO;
    self.selectedObjects=@[self.arrangedObjects[position]];return YES;
}
@end
