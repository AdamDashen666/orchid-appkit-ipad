// Self-contained, public Objective-C declarations for this small example.
// No imported SDK header or Xcode resource is used to build this source.
typedef struct { double x,y; } Point;
typedef struct { double w,h; } Size;
typedef struct { Point origin; Size size; } Rect;
@class NSString, UIColor, UIFont, UIScreen, UIWindow, UIViewController;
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
@interface UIView : UIResponder
- (id)initWithFrame:(Rect)frame;
- (void)setBackgroundColor:(UIColor *)color;
- (void)setAutoresizingMask:(unsigned long)mask;
- (void)addSubview:(UIView *)v;
- (Rect)bounds;
@end
@interface UIViewController : UIResponder
- (UIView *)view;
@end
@interface UIWindow : UIView
- (void)setRootViewController:(UIViewController *)vc;
- (void)makeKeyAndVisible;
@end
@interface UILabel : UIView
- (void)setText:(NSString *)text;
- (void)setNumberOfLines:(long)n;
- (void)setFont:(UIFont *)font;
- (void)setTextAlignment:(long)a;
- (void)setTextColor:(UIColor *)color;
@end
@interface UIColor : NSObject
+ (UIColor *)colorWithRed:(double)r green:(double)g blue:(double)b alpha:(double)a;
+ (UIColor *)whiteColor;
@end
@interface UIFont : NSObject
+ (UIFont *)boldSystemFontOfSize:(double)size;
@end
extern int UIApplicationMain(int, char **, NSString *, NSString *);
extern void NSLog(NSString *,...);
extern int orchid_score(int,int) __attribute__((swiftcall));
@interface OrchardDelegate : UIResponder
@end
static UIWindow *mainWindow;
@implementation OrchardDelegate
- (UIWindow *)window { return mainWindow; }
- (void)setWindow:(UIWindow *)window { mainWindow=window; }
- (signed char)application:(id)application didFinishLaunchingWithOptions:(id)options {
    Rect screen=[[UIScreen mainScreen] bounds];
    mainWindow=[[UIWindow alloc] initWithFrame:screen];
    UIViewController *controller=[[UIViewController alloc] init];
    [mainWindow setRootViewController:controller];
    UIView *canvas=[controller view];
    [canvas setBackgroundColor:[UIColor colorWithRed:.11 green:.14 blue:.26 alpha:1.0]];
    UILabel *label=[[UILabel alloc] initWithFrame:[canvas bounds]];
    [label setAutoresizingMask:18];
    [label setTextColor:[UIColor whiteColor]];
    [label setTextAlignment:1];
    [label setNumberOfLines:0];
    [label setFont:[UIFont boldSystemFontOfSize:34]];
    int result=orchid_score(6,7);
    [label setText:[NSString stringWithFormat:@"Orchid\n\nSwift   6 × 7   =   %d\n\nARM64   ·   UIKit",result]];
    [canvas addSubview:label];
    [mainWindow makeKeyAndVisible];
    NSLog(@"ORCHID_CHILD_READY score=%d",result);
    return 1;
}
@end
int main(int argc, char **argv) {
    @autoreleasepool { return UIApplicationMain(argc,argv,(id)0,@"OrchardDelegate"); }
}
