// Orchard • a small UIKit distance counter, built without SDK headers.
// The declarations below cover just the public API used by this example.
typedef struct { double x,y; } Point;
typedef struct { double w,h; } Size;
typedef struct { Point origin; Size size; } Rect;
@class NSString, UIColor, UIFont, UIScreen, UIWindow, UIViewController, CALayer;
@interface NSObject
+ (id)alloc;
- (id)init;
@end
@interface UIResponder : NSObject @end
@interface NSString : NSObject
+ (id)stringWithFormat:(NSString *)format, ...;
@end
@interface UIScreen : NSObject
+ (UIScreen *)mainScreen;
- (Rect)bounds;
@end
@interface CALayer : NSObject
- (void)setCornerRadius:(double)n;
@end
@interface UIView : UIResponder
- (id)initWithFrame:(Rect)frame;
- (void)setBackgroundColor:(UIColor *)color;
- (void)setAutoresizingMask:(unsigned long)mask;
- (void)addSubview:(UIView *)v;
- (Rect)bounds;
- (CALayer *)layer;
- (void)setAccessibilityIdentifier:(NSString *)name;
- (void)setFrame:(Rect)rect;
@end
@interface UIViewController : UIResponder
- (UIView *)view;
- (void)viewDidLoad;
- (void)viewDidLayoutSubviews;
@end
@interface UIWindow : UIView
- (void)setRootViewController:(UIViewController *)vc;
- (void)makeKeyAndVisible;
@end
@interface UILabel : UIView
- (void)setText:(NSString *)text;
- (void)setFont:(UIFont *)font;
- (void)setTextAlignment:(long)a;
- (void)setTextColor:(UIColor *)color;
- (void)setAdjustsFontSizeToFitWidth:(signed char)fit;
- (void)setMinimumScaleFactor:(double)factor;
@end
@interface UIButton : UIView
+ (UIButton *)buttonWithType:(long)kind;
- (void)setTitle:(NSString *)label forState:(unsigned long)state;
- (void)setTitleColor:(UIColor *)tint forState:(unsigned long)state;
- (UILabel *)titleLabel;
- (void)addTarget:(id)target action:(SEL)selector forControlEvents:(unsigned long)events;
@end
@interface UIColor : NSObject
+ (UIColor *)colorWithRed:(double)r green:(double)g blue:(double)b alpha:(double)a;
+ (UIColor *)whiteColor;
@end
@interface UIFont : NSObject
+ (UIFont *)boldSystemFontOfSize:(double)size;
+ (UIFont *)systemFontOfSize:(double)size;
+ (UIFont *)monospacedDigitSystemFontOfSize:(double)size weight:(double)weight;
@end
extern int UIApplicationMain(int, char **, NSString *, NSString *);
extern void NSLog(NSString *,...);
extern int orchid_score(int,int) __attribute__((swiftcall));

static UIColor *ink(unsigned n) {
    return [UIColor colorWithRed:(n>>16)/255. green:((n>>8)&255)/255. blue:(n&255)/255. alpha:1];
}
static Rect box(double x,double y,double w,double h) { return (Rect){{x,y},{w,h}}; }

@interface TrailViewController : UIViewController @end
static UIView *card,*meter,*fill;
static UILabel *title,*total,*caption,*hint,*tag;
static UIButton *more,*less,*reset;
static int laps;
@implementation TrailViewController
- (UILabel *)label:(NSString *)s size:(double)size color:(unsigned)color {
    UILabel *l=[[UILabel alloc] initWithFrame:box(0,0,1,1)];
    [l setText:s];[l setTextColor:ink(color)];
    [l setFont:[UIFont boldSystemFontOfSize:size]];
    [l setAdjustsFontSizeToFitWidth:1];[l setMinimumScaleFactor:.6];
    [card addSubview:l];return l;
}
- (UIButton *)button:(NSString *)name text:(NSString *)text action:(SEL)action primary:(int)primary {
    UIButton *b=[UIButton buttonWithType:1];
    [b setTitle:text forState:0];
    [[b titleLabel] setFont:[UIFont boldSystemFontOfSize:17]];
    [b setTitleColor:primary?[UIColor whiteColor]:ink(0x175946) forState:0];
    [b setBackgroundColor:ink(primary?0x186451:0xe7f3ec)];
    [[b layer] setCornerRadius:13];
    [b setAccessibilityIdentifier:name];
    [b addTarget:self action:action forControlEvents:64];
    [card addSubview:b];return b;
}
- (void)render {
    int km=orchid_score(laps,7);
    [total setText:[NSString stringWithFormat:@"%d km",km]];
    [caption setText:[NSString stringWithFormat:@"已完成 %d 圈    ·    每圈 7 km",laps]];
    [hint setText:[NSString stringWithFormat:@"目标 70 km     /     %d%%",km*100/70]];
    double progress=km<0?0:km>=70?1:km/70.;
    [fill setFrame:box(0,0,progress*[meter bounds].size.w,10)];
    NSLog(@"ORCHID_CHILD_VALUE laps=%d km=%d",laps,km);
}
- (void)increase:(id)sender { if(laps<99)laps++; [self render]; }
- (void)decrease:(id)sender { if(laps>0)laps--; [self render]; }
- (void)startOver:(id)sender { laps=6; [self render]; }
- (void)viewDidLoad {
    [super viewDidLoad];
    UIView *v=[self view];
    [v setBackgroundColor:ink(0xeaf0ed)];
    card=[[UIView alloc] initWithFrame:[v bounds]];
    [card setBackgroundColor:[UIColor whiteColor]];
    [[card layer] setCornerRadius:30];
    [v addSubview:card];
    tag=[self label:@"ORCHARD    /    TRAIL LOG" size:13 color:0x28705f];
    title=[self label:@"环湖步道" size:31 color:0x152f2b];
    total=[self label:@"" size:70 color:0x145545];
    [total setFont:[UIFont monospacedDigitSystemFontOfSize:70 weight:.35]];
    [total setAccessibilityIdentifier:@"distance"];
    caption=[self label:@"" size:16 color:0x546660];
    [caption setFont:[UIFont systemFontOfSize:16]];
    hint=[self label:@"" size:14 color:0x426459];
    meter=[[UIView alloc] initWithFrame:box(0,0,1,10)];
    [meter setBackgroundColor:ink(0xe2ede7)];
    [[meter layer] setCornerRadius:5];[card addSubview:meter];
    fill=[[UIView alloc] initWithFrame:box(0,0,1,10)];
    [fill setBackgroundColor:ink(0x3e9b79)];[[fill layer] setCornerRadius:5];[meter addSubview:fill];
    less=[self button:@"minus" text:@"− 一圈" action:@selector(decrease:) primary:0];
    more=[self button:@"plus" text:@"+ 一圈" action:@selector(increase:) primary:1];
    reset=[self button:@"reset" text:@"重置" action:@selector(startOver:) primary:0];
    laps=6;[self render];
}
- (void)viewDidLayoutSubviews {
    [super viewDidLayoutSubviews];
    Size s=[[self view] bounds].size;
    double w=s.w>568?508:s.w-32;
    double h=s.h>534?472:s.h-48;
    double x=w>350?36:20;
    double inner=w-x*2, half=(inner-12)/2;
    [card setFrame:box((s.w-w)/2,(s.h-h)/2,w,h)];
    [tag setFrame:box(x,26,inner-90,24)];
    [title setFrame:box(x,57,inner-88,44)];
    [reset setFrame:box(w-x-76,37,76,40)];
    [total setFrame:box(x,h*.25,inner,92)];
    [caption setFrame:box(x,h*.25+94,inner,28)];
    [meter setFrame:box(x,h-185,inner,10)];
    [hint setFrame:box(x,h-164,inner,28)];
    [less setFrame:box(x,h-93,half,54)];
    [more setFrame:box(x+half+12,h-93,half,54)];
    [self render];
}
@end

@interface OrchardDelegate : UIResponder @end
static UIWindow *mainWindow;
@implementation OrchardDelegate
- (UIWindow *)window { return mainWindow; }
- (void)setWindow:(UIWindow *)window { mainWindow=window; }
- (signed char)application:(id)application didFinishLaunchingWithOptions:(id)options {
    mainWindow=[[UIWindow alloc] initWithFrame:[[UIScreen mainScreen] bounds]];
    [mainWindow setRootViewController:[[TrailViewController alloc] init]];
    [mainWindow makeKeyAndVisible];
    NSLog(@"ORCHID_CHILD_READY score=%d",orchid_score(6,7));
    return 1;
}
@end
int main(int argc, char **argv) {
    @autoreleasepool { return UIApplicationMain(argc,argv,(id)0,@"OrchardDelegate"); }
}
