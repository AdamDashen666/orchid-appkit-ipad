#import <UIKit/UIKit.h>
@protocol InkCallback
+ (NSData *)frame:(int)km directory:(NSURL *)folder;
@end

static UIColor *inkColor(int r,int g,int b) {
    return [UIColor colorWithRed:r/255. green:g/255. blue:b/255. alpha:1];
}
@interface InkController:UIViewController
@property(nonatomic,strong) UIImageView *drawing;
@property(nonatomic,strong) UILabel *readout,*result;
@property(nonatomic,strong) UIButton *more,*reset;
@property(nonatomic,strong) UIStackView *stack;
@property(nonatomic,strong) UIView *card;
@property(nonatomic,strong) NSMutableArray *history;
@end
@implementation InkController
- (UILabel *)label:(NSString *)text size:(CGFloat)size weight:(CGFloat)w {
    UILabel *l=[UILabel new];l.text=text;l.numberOfLines=0;
    l.font=[UIFont systemFontOfSize:size weight:w];l.textColor=inkColor(15,54,57);return l;
}
- (UIButton *)button:(NSString *)name action:(SEL)action primary:(BOOL)primary {
    UIButtonConfiguration *c=primary?[UIButtonConfiguration filledButtonConfiguration]:[UIButtonConfiguration tintedButtonConfiguration];
    c.title=name;c.cornerStyle=UIButtonConfigurationCornerStyleMedium;
    c.baseBackgroundColor=inkColor(21,107,91);
    if(!primary)c.baseForegroundColor=inkColor(21,107,91);
    UIButton *b=[UIButton buttonWithConfiguration:c primaryAction:nil];
    [b addTarget:self action:action forControlEvents:UIControlEventTouchUpInside];
    b.accessibilityIdentifier=primary?@"ink.more":@"ink.reset";
    return b;
}
- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor=inkColor(232,240,235);
    self.card=[UIView new]; self.card.backgroundColor=UIColor.whiteColor;self.card.layer.cornerRadius=28;
    self.card.layer.cornerCurve=kCACornerCurveContinuous;
    [self.view addSubview:self.card];
    self.history=[NSMutableArray array];
    UILabel *brand=[self label:@"ORCHID   /   INK                                       M4" size:13 weight:UIFontWeightBold];
    brand.textColor=inkColor(25,118,95); brand.adjustsFontSizeToFitWidth=YES;
    self.readout=[self label:@"" size:46 weight:UIFontWeightBold];
    self.readout.accessibilityIdentifier=@"ink.distance";
    self.drawing=[UIImageView new];self.drawing.layer.cornerRadius=16;
    self.drawing.clipsToBounds=YES; self.drawing.contentMode=UIViewContentModeScaleAspectFit;
    UILabel *head=[self label:@"山径记录" size:21 weight:UIFontWeightSemibold];
    self.result=[self label:@"" size:16 weight:UIFontWeightRegular];
    self.result.accessibilityIdentifier=@"ink.result";
    self.result.textColor=inkColor(65,93,88);
    self.more=[self button:@"增加 7 km" action:@selector(advance) primary:YES];
    self.reset=[self button:@"复位" action:@selector(resetValue) primary:NO];
    UIStackView *bar=[[UIStackView alloc] initWithArrangedSubviews:@[self.reset,self.more]];
    bar.axis=UILayoutConstraintAxisHorizontal;bar.distribution=UIStackViewDistributionFillEqually;bar.spacing=14;
    self.stack=[[UIStackView alloc]initWithArrangedSubviews:@[brand,self.readout,self.drawing,head,self.result,bar]];
    self.stack.axis=UILayoutConstraintAxisVertical;self.stack.spacing=16;
    self.stack.translatesAutoresizingMaskIntoConstraints=NO;self.card.translatesAutoresizingMaskIntoConstraints=NO;
    [self.card addSubview:self.stack];
    NSLayoutConstraint *wide=[self.card.widthAnchor constraintEqualToConstant:636];wide.priority=UILayoutPriorityDefaultHigh;
    UILayoutGuide *safe=self.view.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [self.card.centerXAnchor constraintEqualToAnchor:safe.centerXAnchor],
        [self.card.centerYAnchor constraintEqualToAnchor:safe.centerYAnchor],wide,
        [self.card.widthAnchor constraintLessThanOrEqualToAnchor:safe.widthAnchor constant:-32],
        [self.card.heightAnchor constraintLessThanOrEqualToAnchor:safe.heightAnchor constant:-20],
        [self.stack.leadingAnchor constraintEqualToAnchor:self.card.leadingAnchor constant:28],
        [self.stack.trailingAnchor constraintEqualToAnchor:self.card.trailingAnchor constant:-28],
        [self.stack.topAnchor constraintEqualToAnchor:self.card.topAnchor constant:28],
        [self.stack.bottomAnchor constraintEqualToAnchor:self.card.bottomAnchor constant:-28],
        [bar.heightAnchor constraintEqualToConstant:50],
        [self.drawing.heightAnchor constraintEqualToAnchor:self.drawing.widthAnchor multiplier:336./800.]
    ]];
    [self display:42];
}
- (void)advance {[self display:49];}
- (void)resetValue {[self display:42];}
- (void)display:(int)km {
    NSURL *folder=[NSFileManager.defaultManager URLsForDirectory:NSDocumentDirectory inDomains:NSUserDomainMask].firstObject;
    Class<InkCallback> client=(Class<InkCallback>)NSClassFromString(@"OrchidInk");
    NSData *frame=[client frame:km directory:folder];
    if(frame.length!=800*336*4) {
        self.readout.text=@"检查未通过";
        self.result.text=@"无法完成绘图或临时粘贴板读写。";
        NSLog(@"INK_CALLBACK_FAILED");
        return;
    }
    CGDataProviderRef provider=CGDataProviderCreateWithCFData((__bridge CFDataRef)frame);
    CGColorSpaceRef space=CGColorSpaceCreateDeviceRGB();
    CGImageRef img=CGImageCreate(800,336,8,32,3200,space,kCGImageAlphaPremultipliedLast|kCGBitmapByteOrder32Big,
        provider,NULL,true,kCGRenderingIntentDefault);
    self.drawing.image=[UIImage imageWithCGImage:img];
    CGImageRelease(img);CGColorSpaceRelease(space);CGDataProviderRelease(provider);
    self.readout.text=[NSString stringWithFormat:@"%d km",km];
    self.result.text=@"路径绘制、图形状态恢复和独立粘贴板读写均通过。";
    self.more.enabled=km==42;
    self.reset.enabled=km==49;
    if(self.history.count<12)[self.history addObject:@(km)];
    NSData *trace=[NSJSONSerialization dataWithJSONObject:self.history options:0 error:nil];
    [trace writeToURL:[folder URLByAppendingPathComponent:@"Ink-steps.json"] atomically:YES];
    NSLog(@"INK_DISPLAY %d",km);
}
@end

@interface ShimSceneDelegate:UIResponder <UIWindowSceneDelegate>
@property(nonatomic,strong) UIWindow *window;
@end
@implementation ShimSceneDelegate
- (void)scene:(UIScene *)scene willConnectToSession:(UISceneSession *)session options:(UISceneConnectionOptions *)options {
    self.window=[[UIWindow alloc] initWithWindowScene:(UIWindowScene *)scene];
    self.window.rootViewController=[InkController new];
    [self.window makeKeyAndVisible];
}
@end
@interface InkAppDelegate:UIResponder <UIApplicationDelegate>
@end
@implementation InkAppDelegate
@end
int NSApplicationMain(int argc,const char **argv) {
    return UIApplicationMain(argc,(char **)argv,nil,NSStringFromClass(InkAppDelegate.class));
}
