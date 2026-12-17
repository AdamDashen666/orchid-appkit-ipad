// Our own AppKit client. Compile this file once, as a macOS arm64 executable.
// The Mac control writes to a fresh output directory provided by the test runner.
#import <AppKit/AppKit.h>
#import <objc/runtime.h>
#import <CoreGraphics/CoreGraphics.h>

static const size_t width=800,height=336;
static void color(CGContextRef g,double r,double y,double b) {
    CGContextSetRGBFillColor(g,r/255.,y/255.,b/255.,1);
    CGContextSetRGBStrokeColor(g,r/255.,y/255.,b/255.,1);
}
static NSBezierPath *line(double x,double y,double a,double b) {
    NSBezierPath *p=[NSBezierPath bezierPath];
    [p moveToPoint:NSMakePoint(x,y)]; [p lineToPoint:NSMakePoint(a,b)];
    return p;
}
static void dot(CGContextRef g,double x,double y,CGFloat r) {
    [[NSBezierPath bezierPathWithOvalInRect:NSMakeRect(x-r,y-r,2*r,2*r)] fill];
}
static NSArray *geometry(NSBezierPath *shape) {
    NSMutableArray *rows=[NSMutableArray array];
    CGPathApplyWithBlock(shape.CGPath,^(const CGPathElement *e) {
        int n=e->type==kCGPathElementCloseSubpath?0:
              (e->type==kCGPathElementAddCurveToPoint?3:(e->type==kCGPathElementAddQuadCurveToPoint?2:1));
        NSMutableArray *row=[NSMutableArray arrayWithObject:@(e->type)];
        for (int i=0;i<n;i++)[row addObjectsFromArray:@[@(e->points[i].x),@(e->points[i].y)]];
        [rows addObject:row];
    });
    return rows;
}
static NSMutableDictionary *methods(void) {
    NSMutableDictionary *result=[NSMutableDictionary dictionary];
    NSArray *tests=@[
        @[NSBezierPath.class,@"+bezierPath",@"+bezierPathWithRect:",@"+bezierPathWithOvalInRect:",
        @"-moveToPoint:",@"-lineToPoint:",@"-curveToPoint:controlPoint1:controlPoint2:",@"-closePath",
        @"-lineWidth",@"-setLineWidth:",@"-fill",@"-stroke",@"-containsPoint:",@"-elementCount",
        @"-isEmpty",@"-removeAllPoints",@"-CGPath"],
        @[NSGraphicsContext.class,@"+graphicsContextWithCGContext:flipped:",@"+currentContext",
        @"+setCurrentContext:",@"+saveGraphicsState",@"+restoreGraphicsState",@"-isFlipped",@"-CGContext"],
        @[NSPasteboard.class,@"+pasteboardWithUniqueName",@"-setString:forType:",@"-stringForType:",
        @"-clearContents",@"-releaseGlobally"]
    ];
    for (NSArray *row in tests) for (NSUInteger n=1;n<row.count;n++) {
        NSString *name=row[n];
        SEL key=NSSelectorFromString([name substringFromIndex:1]);
        Class c=row[0];
        Method m=[name hasPrefix:@"+"]?class_getClassMethod(c,key):class_getInstanceMethod(c,key);
        if (!m) return nil;
        result[[NSString stringWithFormat:@"%@ %@",NSStringFromClass(c),name]]=
            [NSString stringWithUTF8String:method_getTypeEncoding(m)];
    }
    return result;
}

@interface OrchidInk:NSObject
@end
@implementation OrchidInk
+ (NSData *)frame:(int)km directory:(NSURL *)directory {
    if (!(km==42||km==49)) return nil;
    NSDictionary *abi=methods();
    if (!abi) {NSLog(@"INK_ABI_MISSING");return nil;}
    // Use new named pasteboards exclusively. Never read the user's general board.
    NSPasteboard *a=[NSPasteboard pasteboardWithUniqueName];
    NSPasteboard *b=[NSPasteboard pasteboardWithUniqueName];
    if (!a||!b||a==b) {NSLog(@"INK_NEED_TWO_BOARDS");return nil;}
    NSString *program=[NSString stringWithFormat:@"let 公里 = %d\n\tprint(公里)  // 山径 🏔",km];
    [a clearContents]; [b clearContents];
    BOOL copied=[a setString:program forType:NSPasteboardTypeString];
    BOOL isolated=[b stringForType:NSPasteboardTypeString]==nil;
    NSString *value=[a stringForType:NSPasteboardTypeString];
    BOOL roundtrip=[program isEqualToString:value];
    BOOL second=[b setString:@"let b = 7" forType:NSPasteboardTypeString];
    [a clearContents];
    BOOL cleared=[a stringForType:NSPasteboardTypeString]==nil;
    BOOL independent=[[b stringForType:NSPasteboardTypeString] isEqualToString:@"let b = 7"];
    [a releaseGlobally]; [b releaseGlobally];
    NSLog(@"INK_BOARDS %d %d %d %d %d %d %@",copied,isolated,roundtrip,second,cleared,independent,NSPasteboardTypeString);
    if (!copied||!isolated||!roundtrip||!second||!cleared||!independent) return nil;
    NSMutableData *buffer=[NSMutableData dataWithLength:width*height*4];
    CGColorSpaceRef space=CGColorSpaceCreateDeviceRGB();
    CGContextRef g=CGBitmapContextCreate(buffer.mutableBytes,width,height,8,4*width,space,
                    kCGImageAlphaPremultipliedLast|kCGBitmapByteOrder32Big);
    CGColorSpaceRelease(space);
    if (!g)return nil;
    NSGraphicsContext *original=NSGraphicsContext.currentContext;
    NSGraphicsContext *canvas=[NSGraphicsContext graphicsContextWithCGContext:g flipped:NO];
    NSGraphicsContext *swapped=[NSGraphicsContext graphicsContextWithCGContext:g flipped:YES];
    NSGraphicsContext.currentContext=canvas;
    CGContextSetShouldAntialias(g,false);
    CGAffineTransform transform=CGContextGetCTM(g);
    [NSGraphicsContext saveGraphicsState];
    CGContextTranslateCTM(g,13,25);
    NSGraphicsContext.currentContext=swapped;
    BOOL flipped=swapped.isFlipped && !canvas.isFlipped && canvas.CGContext==g;
    [NSGraphicsContext restoreGraphicsState];
    BOOL restored=NSGraphicsContext.currentContext==canvas && CGAffineTransformEqualToTransform(transform,CGContextGetCTM(g));
    color(g,13,48,55);
    [[NSBezierPath bezierPathWithRect:NSMakeRect(0,0,width,height)] fill];
    color(g,26,70,74);
    for (int k=40;k<800;k+=60)[line(k,0,k,336) stroke];
    for (int k=36;k<336;k+=45)[line(0,k,800,k) stroke];
    color(g,251,203,113); dot(g,642,255,30);
    NSBezierPath *ridge=[NSBezierPath bezierPath];
    [ridge moveToPoint:NSMakePoint(0,107)];
    [ridge curveToPoint:NSMakePoint(274,240) controlPoint1:NSMakePoint(123,133) controlPoint2:NSMakePoint(160,295)];
    [ridge lineToPoint:NSMakePoint(420,153)];
    [ridge lineToPoint:NSMakePoint(583,231)];
    [ridge lineToPoint:NSMakePoint(800,133)];
    [ridge lineToPoint:NSMakePoint(800,0)];
    [ridge lineToPoint:NSMakePoint(0,0)];
    NSInteger openElements=ridge.elementCount;
    NSArray *openPath=geometry(ridge);
    [ridge closePath];
    NSInteger closedElements=ridge.elementCount;
    NSArray *closedPath=geometry(ridge);
    color(g,32,98,96); [ridge fill];
    BOOL hit=[ridge containsPoint:NSMakePoint(400,66)] && ![ridge containsPoint:NSMakePoint(395,297)];
    NSInteger elements=ridge.elementCount;
    NSBezierPath *trail=[NSBezierPath bezierPath];
    [trail moveToPoint:NSMakePoint(52,64)];
    [trail curveToPoint:NSMakePoint(269,172) controlPoint1:NSMakePoint(164,52) controlPoint2:NSMakePoint(188,199)];
    [trail curveToPoint:NSMakePoint(525,144) controlPoint1:NSMakePoint(350,146) controlPoint2:NSMakePoint(419,51)];
    if (km==49) [trail curveToPoint:NSMakePoint(746,192) controlPoint1:NSMakePoint(608,225) controlPoint2:NSMakePoint(639,126)];
    color(g,150,244,207);
    trail.lineWidth=6;
    [trail stroke];
    BOOL stroked=trail.lineWidth==6 && !trail.isEmpty;
    int count=km==49?4:3;
    double x[4]={52,269,525,746},y[4]={64,172,144,192};
    for(int i=0;i<count;i++){
        color(g,13,48,55);dot(g,x[i],y[i],15);
        if(i==count-1)color(g,251,203,113);else color(g,150,244,207);
        dot(g,x[i],y[i],9);
    }
    [trail removeAllPoints];
    BOOL empty=trail.isEmpty && trail.elementCount==0;
    CGContextFlush(g);
    NSGraphicsContext.currentContext=original;
    CGContextRelease(g);
    NSLog(@"INK_GRAPHICS %d %d %d %ld %d %d",flipped,restored,hit,(long)elements,stroked,empty);
    NSLog(@"INK_PATH %ld %ld %ld %@",(long)openElements,(long)closedElements,(long)elements,
        [[NSString alloc]initWithData:[NSJSONSerialization dataWithJSONObject:closedPath options:0 error:nil] encoding:NSUTF8StringEncoding]);
    if(!flipped||!restored||!hit||!stroked||!empty||openElements!=7||closedElements<=openElements||
        elements!=closedElements||!closedPath.count)return nil;
    NSString *key=[NSString stringWithFormat:@"Ink-%d",km];
    NSDictionary *report=@{@"schema":@1,@"km":@(km),@"width":@(width),@"height":@(height),
        @"type":NSPasteboardTypeString,@"source":value,@"markers":@(count),@"elements":@(elements),
        @"open":openPath,@"closed":closedPath,@"openElements":@(openElements),@"closedElements":@(closedElements),
        @"isolated":@(isolated && independent),@"cleared":@(cleared),@"flipped":@(flipped),
        @"restored":@(restored),@"hit":@(hit),@"emptied":@(empty),@"stroke":@(stroked),@"abi":abi};
    NSData *data=[NSJSONSerialization dataWithJSONObject:report options:NSJSONWritingSortedKeys error:nil];
    if (![buffer writeToURL:[directory URLByAppendingPathComponent:[key stringByAppendingString:@".rgba"]] atomically:YES] ||
        ![data writeToURL:[directory URLByAppendingPathComponent:[key stringByAppendingString:@".json"]] atomically:YES])return nil;
    NSLog(@"INK_FRAME %d %lu %lu",km,(unsigned long)buffer.length,(unsigned long)abi.count);
    return buffer;
}
@end

int main(int argc,const char **argv) {
    @autoreleasepool {
        if(argc==3 && !strcmp(argv[1],"--capture")) {
            NSURL *folder=[NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[2]] isDirectory:YES];
            NSData *a=[OrchidInk frame:42 directory:folder],*b=[OrchidInk frame:49 directory:folder];
            return (a && b && ![a isEqual:b])?0:3;
        }
        return NSApplicationMain(argc,argv);
    }
}
