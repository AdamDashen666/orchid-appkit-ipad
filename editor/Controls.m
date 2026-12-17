static UIColor *rgb(unsigned v) {
    return [UIColor colorWithRed:((v>>16)&255)/255.0 green:((v>>8)&255)/255.0 blue:(v&255)/255.0 alpha:1];
}
static void fireAction(id target, SEL sel, id sender) {
    if (target && sel && [target respondsToSelector:sel]) ((void(*)(id,SEL,id))objc_msgSend)(target,sel,sender);
}
@interface NSMenuItem : NSObject
@property(nonatomic,copy) NSString *title;
@property(nonatomic,strong) id representedObject;
@property(weak) id target;
@property SEL action;
@end
@implementation NSMenuItem
@end
@interface NSMenu : NSObject
@property(nonatomic,strong) NSMutableArray *items;
@end
@implementation NSMenu
- (instancetype)initWithTitle:(NSString *)title {
    if ((self=[super init])) _items=[NSMutableArray new];
    return self;
}
- (NSMenuItem *)addItemWithTitle:(NSString *)title action:(SEL)sel keyEquivalent:(NSString *)key {
    NSMenuItem *item=[NSMenuItem new];
    item.action=sel; item.title=title; [_items addObject:item]; return item;
}
@end
@interface NSControl : NSView
@property(weak) id target;
@property SEL action;
@end
@implementation NSControl
@end
@interface NSButton : NSControl
@property(nonatomic,strong) UIButton *control;
@property(nonatomic,copy) NSString *title;
@end
@implementation NSButton
- (instancetype)initWithFrame:(CGRect)frame {
    if ((self=[super initWithFrame:frame])) {
        self.control=[UIButton buttonWithType:UIButtonTypeSystem];
        [self.hostView addSubview:self.control];
        [self.control addTarget:self action:@selector(invoke:) forControlEvents:UIControlEventTouchUpInside];
        self.control.layer.cornerRadius=10;
        self.control.layer.cornerCurve=kCACornerCurveContinuous;
        self.control.clipsToBounds=YES;
    }
    return self;
}
+ (instancetype)buttonWithTitle:(NSString *)title target:(id)t action:(SEL)s {
    NSButton *b=[self new]; b.target=t; b.action=s; b.title=title; return b;
}
- (void)invoke:(id)sender { fireAction(self.target,self.action,self); }
- (void)setTitle:(NSString *)s { _title=s.copy; [self.control setTitle:s forState:UIControlStateNormal]; self.control.accessibilityLabel=s; }
- (void)setIdentifier:(NSString *)role {
    [super setIdentifier:role];
    self.hostView.accessibilityIdentifier=nil;
    UIButton *button=self.control;
    BOOL row=[role isEqual:@"entry"] || [role isEqual:@"selected"];
    BOOL active=[role isEqual:@"selected"];
    BOOL primary=[role isEqual:@"run"];
    BOOL quiet=[role isEqual:@"refresh"] || [role isEqual:@"copy"];
    button.accessibilityIdentifier=row?self.title:role;
    button.backgroundColor=primary?rgb(0x5D46CE):active?rgb(0xE1DDFB):row||quiet?UIColor.clearColor:rgb(0xF1F2FA);
    UIColor *ink=primary?UIColor.whiteColor:(active || [role isEqual:@"save"] || [role isEqual:@"new"])?rgb(0x5238C0):rgb(0x39435B);
    button.tintColor=ink;
    [button setTitleColor:ink forState:UIControlStateNormal];
    button.titleLabel.font=[UIFont systemFontOfSize:row?15:14 weight:row&&!active?UIFontWeightRegular:UIFontWeightSemibold];
    button.titleLabel.lineBreakMode=NSLineBreakByTruncatingMiddle;
    button.contentHorizontalAlignment=row?UIControlContentHorizontalAlignmentLeft:UIControlContentHorizontalAlignmentCenter;
    button.layoutMargins=UIEdgeInsetsMake(0,row?10:2,0,row?10:2);
    NSDictionary *icons=@{@"entry":@"doc.text",@"selected":@"doc.text.fill",@"new":@"plus",@"open":@"folder",@"refresh":@"arrow.clockwise",@"run":@"play.fill",@"save":@"square.and.arrow.down"};
    NSString *symbol=row&&[self.title.pathExtension.lowercaseString isEqual:@"swift"]?@"swift":icons[role];
    if (symbol) {
        UIImage *image=[UIImage systemImageNamed:symbol withConfiguration:[UIImageSymbolConfiguration configurationWithPointSize:14 weight:UIImageSymbolWeightMedium]];
        [button setImage:image forState:UIControlStateNormal];
        [button setTitle:[@"  " stringByAppendingString:self.title ?: @""] forState:UIControlStateNormal];
        if (row && [symbol isEqual:@"swift"]) button.tintColor=rgb(0xE55C2C);
    }
}
- (void)layout {
    UIButton *b=self.control;
    b.frame=self.hostView.bounds;
    if ([@[@"save",@"open",@"run",@"refresh"] containsObject:self.identifier]) {
        b.imageView.hidden=b.bounds.size.width<66;
        if (b.bounds.size.width<66) {
            if (!b.currentImage) return;
            [b setImage:nil forState:UIControlStateNormal];
            [b setTitle:self.title forState:UIControlStateNormal];
        } else if (!b.currentImage) {
            [self setIdentifier:self.identifier];
        }
    }
    b.titleLabel.adjustsFontSizeToFitWidth=YES;
    b.titleLabel.minimumScaleFactor=.78;
}
@end
@interface NSPopUpButton : NSButton
@property(nonatomic,strong) NSMenu *menu;
@end
@implementation NSPopUpButton
- (instancetype)initWithFrame:(CGRect)frame pullsDown:(BOOL)pull {
    if ((self=[super initWithFrame:frame])) self.title=@"打开";
    return self;
}
- (void)setMenu:(NSMenu *)menu {
    _menu=menu;
    NSMutableArray *list=[NSMutableArray array];
    for (NSMenuItem *item in menu.items) {
        if (!item.action) { self.title=item.title;continue; }
        [list addObject:[UIAction actionWithTitle:item.title image:[self.identifier isEqual:@"open"]?[UIImage systemImageNamed:@"doc.text"]:nil identifier:nil handler:^(UIAction *a){
            fireAction(item.target,item.action,item);
        }]];
    }
    if ([self.identifier isEqual:@"open"]) [self.control setTitle:@"  打开" forState:UIControlStateNormal];
    self.control.menu=[UIMenu menuWithTitle:[self.identifier isEqual:@"open"]?@"本机文件":self.title children:list];
    self.control.showsMenuAsPrimaryAction=YES;
}
@end

@interface NSTextField : NSControl
@property(nonatomic,strong) UILabel *label;
@property(nonatomic,copy) NSString *stringValue;
@end
@implementation NSTextField
+ (instancetype)labelWithString:(NSString *)s {
    NSTextField *f=[self new]; f.label=[UILabel new];
    [f.hostView addSubview:f.label]; f.stringValue=s; return f;
}
- (void)setStringValue:(NSString *)s {
    _stringValue=s.copy; self.label.text=s;
    if ([self.identifier isEqual:@"status"]) {
        BOOL issue=[s containsString:@"失败"] || [s containsString:@"错误"] || [s hasPrefix:@"第 "] || [s containsString:@"变动"] || [s containsString:@"先保存"];
        self.label.textColor=issue?rgb(0xB43424):rgb(0x14715B);
    }
}
- (void)setIdentifier:(NSString *)role {
    [super setIdentifier:role];
    self.hostView.accessibilityIdentifier=nil;
    self.label.accessibilityIdentifier=role;
    BOOL brand=[role isEqual:@"brand"], file=[role isEqual:@"file"];
    if (file) {
        self.label.adjustsFontSizeToFitWidth=YES;
        self.label.minimumScaleFactor=0.79;
        self.label.lineBreakMode=NSLineBreakByTruncatingMiddle;
    }
    self.label.font=[UIFont systemFontOfSize:brand?25:file?16:13 weight:brand?UIFontWeightBold:file?UIFontWeightSemibold:UIFontWeightMedium];
    self.label.textColor=brand?rgb(0x5D46CE):file?rgb(0x222637):rgb(0x636E87);
    if ([role isEqual:@"metrics"]) { self.label.textAlignment=NSTextAlignmentRight; self.label.font=[UIFont monospacedSystemFontOfSize:12 weight:UIFontWeightRegular]; }
    if ([role isEqual:@"status"]) self.label.numberOfLines=2;
    if ([role isEqual:@"consoleTitle"]) {self.label.font=[UIFont monospacedSystemFontOfSize:12 weight:UIFontWeightMedium]; self.label.textColor=rgb(0x57459A);}
    if ([role isEqual:@"place"]) {
        self.label.text=@"◉   本机文件"; self.label.textColor=rgb(0x4A5770);
    }
}
- (void)layout { self.label.frame=self.hostView.bounds; }
@end
@interface NSScrollView : NSView
@property BOOL hasVerticalScroller;
@property(nonatomic,strong) NSView *documentView;
@end
@implementation NSScrollView
- (void)setDocumentView:(NSView *)view {
    [_documentView removeFromSuperview]; _documentView=view;
    [self addSubview:view]; [self.hostView setNeedsLayout];
    self.hostView.backgroundColor=rgb(0xE5E7F0);
    self.hostView.clipsToBounds=YES;
}
- (void)layout { self.documentView.frame=CGRectInset(self.bounds,0,1); }
@end
