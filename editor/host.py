"""Patch an isolated copy for document-style apps; game targets remain unchanged."""
from pathlib import Path
import os,sys
source=Path("reference/shim/overrides/AppKit.m").read_text(encoding='utf-8')
# UI delegates must report optional methods as absent. The game's generic
# method resolver synthesizes a nil-return method even for non-object types.
source=source.replace("\nSHIM_RESOLVE\n","\n")
def replace(a,b):
    global source
    assert source.count(a)==1,a
    source=source.replace(a,b)
replace('[app.delegate performSelector:delegateSel withObject:n]','((void (*)(id, SEL, id))objc_msgSend)(app.delegate,delegateSel,n)')
replace('@interface NSView : NSResponder','''@interface NSView : NSResponder
@property (nonatomic,copy) NSString *identifier;
- (void)layout;
- (void)syncHost;''')
replace('@implementation NSView\n','''@implementation NSView
@synthesize frame=_frame, identifier=_identifier;
- (void)setIdentifier:(NSString *)identifier {
    _identifier=identifier.copy;
    self.hostView.accessibilityIdentifier=identifier;
    if ([identifier isEqual:@"rail"]) self.hostView.backgroundColor=[UIColor colorWithRed:.945 green:.95 blue:.98 alpha:1];
}
- (void)setFrame:(CGRect)rect {
    _frame=rect;
    if (!CGRectEqualToRect(self.hostView.frame,rect)) self.hostView.frame=rect;
}
- (void)setNeedsLayout:(BOOL)b { if (b) [self.hostView setNeedsLayout]; }
- (void)attachCompiler:(UIView *)view {
    view.userInteractionEnabled=NO; view.accessibilityElementsHidden=YES;
    [self.hostView insertSubview:view atIndex:0];
}
- (void)syncHost { _frame=self.hostView.frame; [self layout]; }
- (void)layout {}
''')
replace("v.hostView.userInteractionEnabled = NO;  // touches stay with the window's host view",'v.hostView.userInteractionEnabled = YES;')
start=source.index('    self.nsView.frame = self.bounds;')
end=source.index('- (NSEvent *)eventOfType:',start)
source=source[:start]+'''    [self.nsView syncHost];
}
'''+source[end:]
start=source.index('    if (self.gestureRecognizers.count) return;')
end=source.index('- (void)scroll:',start)
source=source[:start]+'''}
'''+source[end:]
replace("static void ShimAttach(NSWindow *w) {", """@interface OrchidWindows : UIStackView
@end
@implementation OrchidWindows
- (void)layoutSubviews {
    UILayoutConstraintAxis axis=self.bounds.size.width<690 ? UILayoutConstraintAxisVertical : UILayoutConstraintAxisHorizontal;
    if (self.axis!=axis) self.axis=axis;
    [super layoutSubviews];
}
@end
static OrchidWindows *panes;
static void ShimAttach(NSWindow *w) {""")
replace("if (v.superview == gRootVC.view) return;", "if (panes && v.superview == panes) return;")
replace('    [gRootVC.view addSubview:v];','''    if (!panes) {
        panes=[OrchidWindows new];
        panes.distribution=UIStackViewDistributionFillEqually;
        panes.spacing=2;
        panes.backgroundColor=[UIColor colorWithRed:.84 green:.86 blue:.92 alpha:1];
        [gRootVC.view addSubview:panes];
        panes.translatesAutoresizingMaskIntoConstraints=NO;
        [NSLayoutConstraint activateConstraints:@[
          [panes.topAnchor constraintEqualToAnchor:gRootVC.view.safeAreaLayoutGuide.topAnchor],
          [panes.leadingAnchor constraintEqualToAnchor:gRootVC.view.safeAreaLayoutGuide.leadingAnchor],
          [panes.trailingAnchor constraintEqualToAnchor:gRootVC.view.safeAreaLayoutGuide.trailingAnchor],
          [panes.bottomAnchor constraintEqualToAnchor:gRootVC.view.keyboardLayoutGuide.topAnchor]
        ]];
    }
    v.backgroundColor=UIColor.whiteColor;
    v.translatesAutoresizingMaskIntoConstraints=NO;
    [panes addArrangedSubview:v];''')
replace('gRootVC.view.backgroundColor = UIColor.blackColor;', 'gRootVC.view.backgroundColor = UIColor.whiteColor;')
replace('    gRootVC = [ShimViewController new];','    self.window.overrideUserInterfaceStyle=UIUserInterfaceStyleLight;\n    gRootVC = [ShimViewController new];')
# Do not silently accept a modal prompt. The asynchronous path must wait
# for a real selection. Keep the upstream tree unmodified.
start=source.index('// MARK: NSAlert')
end=source.index('@end',source.index('@implementation NSAlert',start))+4
source=source[:start]+source[end:]
for unit in ('editor/Controls.m','editor/Text.m','launch/AlertBridge.m'):
    source+='\n'+Path(unit).read_text(encoding='utf-8')
assert source.count('@implementation NSAlert')==1 and 'NSAlertFirstButtonReturn' not in source
if os.environ.get('ORCHID_MATCH_ALERT_STYLE')=='1':
    source='#define ORCHID_MATCH_ALERT_STYLE 1\n'+source
Path(sys.argv[1]).write_text(source,encoding='utf-8')
