// Deliberately small UIKit implementations of only the selectors used by this Mac fixture.
@interface StudioFont : NSObject
@property(nonatomic,strong) UIFont *native;
@end
@implementation StudioFont
+ (StudioFont *)boldSystemFontOfSize:(CGFloat)size {StudioFont *v=[self new];v.native=[UIFont boldSystemFontOfSize:size];return v;}
+ (StudioFont *)systemFontOfSize:(CGFloat)size {StudioFont *v=[self new];v.native=[UIFont systemFontOfSize:size];return v;}
@end
@interface StudioColor : NSObject
@property(nonatomic,strong) UIColor *native;
@end
@implementation StudioColor
+ (StudioColor *)make:(UIColor *)color {StudioColor *v=[self new];v.native=color;return v;}
+ (StudioColor *)systemIndigoColor {return [self make:UIColor.systemIndigoColor];}
+ (StudioColor *)labelColor {return [self make:UIColor.labelColor];}
+ (StudioColor *)secondaryLabelColor {return [self make:UIColor.secondaryLabelColor];}
@end
@implementation NSTextField (Style)
- (void)setFont:(StudioFont *)font { self.label.font=font.native; }
- (void)setTextColor:(StudioColor *)color { self.label.textColor=color.native; }
@end

@interface NSSearchField : NSTextField
@property(nonatomic,strong) UISearchTextField *search;
@end
@implementation NSSearchField
- (instancetype)initWithFrame:(CGRect)frame {
    if ((self=[super initWithFrame:frame])) {
        _search=[[UISearchTextField alloc] initWithFrame:CGRectZero];
        _search.accessibilityIdentifier=@"search";
        _search.autocorrectionType=UITextAutocorrectionTypeNo;
        _search.autocapitalizationType=UITextAutocapitalizationTypeNone;
        [_search addTarget:self action:@selector(change:) forControlEvents:UIControlEventEditingChanged|UIControlEventEditingDidEndOnExit];
        [self.hostView addSubview:_search];
    }
    return self;
}
- (void)layout { self.search.frame=self.hostView.bounds; }
- (void)change:(id)sender { fireAction(self.target,self.action,self); }
- (void)setPlaceholderString:(NSString *)text { self.search.placeholder=text; }
- (void)setStringValue:(NSString *)text { self.search.text=text; }
- (NSString *)stringValue { return self.search.text ?: @""; }
@end

@interface NSSplitView : NSView
@property(nonatomic,getter=isVertical) BOOL vertical;
@property(nonatomic) CGFloat distance;
@end
@implementation NSSplitView
- (void)addArrangedSubview:(NSView *)view {
    [self addSubview:view];
    if (self.shimSubviews.count==1) view.hostView.backgroundColor=rgb(0xF1F3FB);
    [self.hostView setNeedsLayout];
}
- (void)setPosition:(CGFloat)value ofDividerAtIndex:(NSInteger)index {
    if(index) return;
    self.distance=value;
    [self.hostView setNeedsLayout];
}
- (void)layout {
    if (self.shimSubviews.count!=2) return;
    CGFloat width=self.bounds.size.width,height=self.bounds.size.height;
    CGFloat length=self.vertical?width:height;
    CGFloat left=MIN(MAX(1,self.distance?:length*.3),MAX(1,length-2));
    self.shimSubviews[0].frame=self.vertical?CGRectMake(0,0,left,height):CGRectMake(0,0,width,left);
    self.shimSubviews[1].frame=self.vertical?CGRectMake(left+1,0,MAX(1,width-left-1),height):CGRectMake(0,left+1,width,MAX(1,height-left-1));
}
@end
