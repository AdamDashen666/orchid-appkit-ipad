// A deliberately narrow AppKit implementation backed by the public UIKit
// and Core Graphics APIs. Only the operations of our own Ink.m client are supported.
#import <UIKit/UIKit.h>
#import <CoreGraphics/CoreGraphics.h>

static NSString *const currentKey=@"org.localtest.orchidink.context";
static NSString *const stackKey=@"org.localtest.orchidink.stack";
@interface NSGraphicsContext:NSObject {
    CGContextRef _cg;
    BOOL _flipped;
}
+ (instancetype)graphicsContextWithCGContext:(CGContextRef)g flipped:(BOOL)f;
@property(class,strong) NSGraphicsContext *currentContext;
@property(readonly) CGContextRef CGContext;
@property(readonly,getter=isFlipped) BOOL flipped;
@end
@implementation NSGraphicsContext
+ (instancetype)graphicsContextWithCGContext:(CGContextRef)g flipped:(BOOL)f {
    if(!g)return nil;
    NSGraphicsContext *result=[self new];
    result->_cg=CGContextRetain(g); result->_flipped=f;
    return result;
}
- (void)dealloc { if(_cg)CGContextRelease(_cg); }
- (CGContextRef)CGContext {return _cg;}
- (BOOL)isFlipped {return _flipped;}
+ (NSGraphicsContext *)currentContext {return NSThread.currentThread.threadDictionary[currentKey];}
+ (void)setCurrentContext:(NSGraphicsContext *)v {
    NSMutableDictionary *thread=NSThread.currentThread.threadDictionary;
    if(v)thread[currentKey]=v;else [thread removeObjectForKey:currentKey];
}
+ (void)saveGraphicsState {
    NSMutableDictionary *thread=NSThread.currentThread.threadDictionary;
    NSMutableArray *stack=thread[stackKey];
    if(!stack)thread[stackKey]=stack=[NSMutableArray array];
    NSGraphicsContext *active=self.currentContext;
    if(active)CGContextSaveGState(active.CGContext);
    [stack addObject:active?:NSNull.null];
}
+ (void)restoreGraphicsState {
    NSMutableDictionary *thread=NSThread.currentThread.threadDictionary;
    NSMutableArray *stack=thread[stackKey];
    if(!stack.count)return;
    id top=stack.lastObject;
    [stack removeLastObject];
    self.currentContext=top==NSNull.null?nil:top;
    if(self.currentContext)CGContextRestoreGState(self.currentContext.CGContext);
    if(!stack.count)[thread removeObjectForKey:stackKey];
}
@end

@interface NSBezierPath:NSObject
@property(nonatomic,strong) UIBezierPath *path;
@property(nonatomic) CGFloat lineWidth;
@end
@implementation NSBezierPath
- (instancetype)init {if((self=[super init])){_path=[UIBezierPath bezierPath];_lineWidth=1;}return self;}
+ (instancetype)bezierPath {return [self new];}
+ (instancetype)bezierPathWithRect:(CGRect)r {
    NSBezierPath *p=[self new];p.path=[UIBezierPath bezierPathWithRect:r];return p;
}
+ (instancetype)bezierPathWithOvalInRect:(CGRect)r {
    NSBezierPath *p=[self new];p.path=[UIBezierPath bezierPathWithOvalInRect:r];return p;
}
- (void)moveToPoint:(CGPoint)p {[self.path moveToPoint:p];}
- (void)lineToPoint:(CGPoint)p {[self.path addLineToPoint:p];}
- (void)curveToPoint:(CGPoint)p controlPoint1:(CGPoint)a controlPoint2:(CGPoint)b {
    [self.path addCurveToPoint:p controlPoint1:a controlPoint2:b];
}
- (void)closePath {
    if (self.path.isEmpty) return;
    [self.path closePath];
    // The Mac client sees an explicit move to the beginning of the closed subpath.
    [self.path moveToPoint:self.path.currentPoint];
}
- (void)removeAllPoints {[self.path removeAllPoints];}
- (CGPathRef)CGPath {return self.path.CGPath;}
- (BOOL)isEmpty {return CGPathIsEmpty(self.path.CGPath);}
- (NSInteger)elementCount {
    __block NSInteger count=0;
    CGPathApplyWithBlock(self.path.CGPath,^(const CGPathElement *e){(void)e;count++;});
    return count;
}
- (BOOL)containsPoint:(CGPoint)p {return CGPathContainsPoint(self.path.CGPath,NULL,p,false);}
- (void)paint:(BOOL)stroke {
    CGContextRef target=NSGraphicsContext.currentContext.CGContext;
    if(!target)return;
    CGContextSaveGState(target);
    // AppKit's default curve flatness, in the local graphics state only.
    CGContextSetFlatness(target,0.6);
    CGContextBeginPath(target);
    CGContextAddPath(target,self.path.CGPath);
    if(stroke){CGContextSetLineWidth(target,self.lineWidth);CGContextStrokePath(target);}
    else CGContextFillPath(target);
    CGContextRestoreGState(target);
}
- (void)fill {[self paint:NO];}
- (void)stroke {[self paint:YES];}
@end

NSString *const NSPasteboardTypeString=@"public.utf8-plain-text";
@interface NSPasteboard:NSObject
@property(nonatomic,strong) UIPasteboard *local;
@end
@implementation NSPasteboard
+ (instancetype)pasteboardWithUniqueName {
    if(!NSThread.isMainThread)return nil;
    NSPasteboard *b=[self new];
    b.local=[UIPasteboard pasteboardWithUniqueName];
    return b.local?b:nil;
}
- (NSInteger)clearContents {
    if(!self.local)return 0;
    self.local.items=@[];
    return self.local.changeCount;
}
- (BOOL)setString:(NSString *)s forType:(NSString *)type {
    if(!s||!self.local||![type isEqualToString:NSPasteboardTypeString])return NO;
    self.local.string=s;
    return [self.local.string isEqualToString:s];
}
- (NSString *)stringForType:(NSString *)type {
    return [type isEqualToString:NSPasteboardTypeString]?self.local.string:nil;
}
- (oneway void)releaseGlobally {
    if(!self.local)return;
    [UIPasteboard removePasteboardWithName:self.local.name];
    self.local=nil;
}
@end
