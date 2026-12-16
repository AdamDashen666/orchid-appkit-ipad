@interface Gutter : UIView
@property(weak) UITextView *editor;
@property(copy) NSArray<NSNumber *> *starts;
@end
@implementation Gutter
- (void)drawRect:(CGRect)rect {
    UITextView *v=self.editor;
    if (!v) return;
    NSLayoutManager *layout=v.layoutManager;
    NSDictionary *style=@{NSFontAttributeName:[UIFont monospacedDigitSystemFontOfSize:13 weight:UIFontWeightRegular],NSForegroundColorAttributeName:rgb(0x8992A8)};
    CGFloat top=v.textContainerInset.top-v.contentOffset.y;
    NSUInteger size=v.textStorage.length;
    NSRange visible=[layout glyphRangeForBoundingRect:CGRectOffset(v.bounds,0,-v.textContainerInset.top) inTextContainer:v.textContainer];
    NSRange chars=[layout characterRangeForGlyphRange:visible actualGlyphRange:NULL];
    NSInteger start=[self.starts indexOfObject:@(chars.location) inSortedRange:NSMakeRange(0,self.starts.count) options:NSBinarySearchingInsertionIndex usingComparator:^NSComparisonResult(NSNumber *a, NSNumber *b){return [a compare:b];}];
    for (NSInteger i=MAX(0,start-1);i<(NSInteger)self.starts.count;i++) {
        NSUInteger pos=self.starts[i].unsignedIntegerValue;
        if (pos>size || pos>NSMaxRange(chars)) break;
        CGRect fragment=pos==size?layout.extraLineFragmentRect:[layout lineFragmentRectForGlyphAtIndex:[layout glyphIndexForCharacterAtIndex:pos] effectiveRange:NULL];
        NSString *value=[NSString stringWithFormat:@"%ld",(long)i+1];
        [value drawAtPoint:CGPointMake(self.bounds.size.width-10-[value sizeWithAttributes:style].width,top+fragment.origin.y+2) withAttributes:style];
    }
}
@end
@protocol LabTextDelegate <NSObject>
- (void)textDidChange:(NSNotification *)n;
@end
@interface NSTextView : NSView <UITextViewDelegate>
@property(weak) id<LabTextDelegate> delegate;
@property BOOL richText,automaticQuoteSubstitutionEnabled,automaticDashSubstitutionEnabled,verticallyResizable,horizontallyResizable;
@property BOOL console;
@property(strong) UITextView *view;
@property(strong) Gutter *gutter;
@end
@implementation NSTextView
- (instancetype)initWithFrame:(CGRect)frame {
    if ((self=[super initWithFrame:frame])) {
        _view=[[UITextView alloc] initWithFrame:CGRectZero textContainer:nil];
        _view.font=[UIFont monospacedSystemFontOfSize:16 weight:UIFontWeightRegular];
        _view.accessibilityIdentifier=@"source";
        _view.smartQuotesType=UITextSmartQuotesTypeNo;
        _view.smartDashesType=UITextSmartDashesTypeNo;
        _view.smartInsertDeleteType=UITextSmartInsertDeleteTypeNo;
        _view.autocorrectionType=UITextAutocorrectionTypeNo;
        _view.spellCheckingType=UITextSpellCheckingTypeNo;
        _view.autocapitalizationType=UITextAutocapitalizationTypeNone;
        _view.keyboardDismissMode=UIScrollViewKeyboardDismissModeInteractive;
        _view.backgroundColor=UIColor.whiteColor;
        _view.tintColor=rgb(0x5D46CE);
        _view.textContainerInset=UIEdgeInsetsMake(22,12,32,12);
        _view.delegate=self;
        _gutter=[Gutter new]; _gutter.editor=_view; _gutter.backgroundColor=rgb(0xF8F9FD);
        [self.hostView addSubview:_view]; [self.hostView addSubview:_gutter];
    }
    return self;
}
- (void)setIdentifier:(NSString *)role {
    [super setIdentifier:role];
    self.hostView.accessibilityIdentifier=nil;
    if ([role isEqual:@"console"]) {
        self.console=YES;self.gutter.hidden=YES;
        self.view.accessibilityIdentifier=@"console";
        self.view.backgroundColor=rgb(0xF7F8FE);
        self.view.textColor=rgb(0x26344E);
        self.view.font=[UIFont monospacedSystemFontOfSize:14 weight:UIFontWeightRegular];
        self.view.textContainerInset=UIEdgeInsetsMake(12,13,16,13);
        self.view.selectable=YES;
    }
}
- (void)setEditable:(BOOL)b { self.view.editable=b; }
- (BOOL)isEditable { return self.view.editable; }
- (void)setFont:(UIFont *)font { self.view.font=font; }
- (NSString *)string { return self.view.text ?: @""; }
- (void)setString:(NSString *)text {
    self.view.text=text;
    [self.view.undoManager removeAllActions];
    [self highlight];
}
- (NSRange)selectedRange { return self.view.selectedRange; }
- (void)setSelectedRange:(NSRange)range { self.view.selectedRange=range; }
- (void)selectAll:(id)sender {
    [self.view becomeFirstResponder];
    self.view.selectedRange=NSMakeRange(0,self.view.textStorage.length);
}
- (void)insertText:(NSString *)text replacementRange:(NSRange)range {
    if (self.view.markedTextRange || NSMaxRange(range)>self.view.textStorage.length) return;
    self.view.selectedRange=range;
    [self.view insertText:text];
}
- (void)scrollRangeToVisible:(NSRange)range { [self.view scrollRangeToVisible:range]; }
- (void)layout {
    CGFloat width=self.bounds.size.width, h=self.bounds.size.height;
    CGFloat margin=self.console?0:width<470?39:52;
    self.view.frame=CGRectMake(margin,0,MAX(1,width-margin),h);
    self.gutter.frame=CGRectMake(0,0,margin,h);
    [self.gutter setNeedsDisplay];
}
- (void)highlight {
    if (self.console || self.view.markedTextRange) return;
    NSString *text=self.string;
    NSMutableArray *lines=[NSMutableArray arrayWithObject:@0];
    NSUInteger n=text.length;
    for (NSUInteger i=0;i<n;i++) if ([text characterAtIndex:i]=='\n') [lines addObject:@(i+1)];
    self.gutter.starts=lines;
    [self.gutter setNeedsDisplay];
    static NSRegularExpression *regex;
    static dispatch_once_t once;
    dispatch_once(&once,^{
        regex=[NSRegularExpression regularExpressionWithPattern:@"(//[^\\n]*)|(\"(?:[^\"\\\\\\n]|\\\\.)*\")|(\\b(?:import|class|struct|enum|var|let|func|for|in|if|else|return|guard|throw|throws|async|await|true|false|nil|public|private|switch|case|default|while|break|continue|protocol|extension|static|self|try|do|catch)\\b)|(\\b[A-Z][a-zA-Z0-9_]*\\b)|(\\b[0-9]+(?:\\.[0-9]+)?\\b)" options:0 error:NULL];
    });
    UIColor *ink=rgb(0x26344E);
    NSArray *palette=@[rgb(0x76849D),rgb(0xB7373A),rgb(0x8535AA),rgb(0x007B76),rgb(0x2957D5)];
    NSTextStorage *storage=self.view.textStorage;
    [storage beginEditing];
    [storage addAttribute:NSForegroundColorAttributeName value:ink range:NSMakeRange(0,n)];
    if (n<=32768) [regex enumerateMatchesInString:text options:0 range:NSMakeRange(0,n) usingBlock:^(NSTextCheckingResult *match, NSMatchingFlags flags, BOOL *stop) {
        for (NSUInteger i=1;i<match.numberOfRanges;i++) if ([match rangeAtIndex:i].location!=NSNotFound) {
            [storage addAttribute:NSForegroundColorAttributeName value:palette[i-1] range:match.range]; break;
        }
    }];
    [storage endEditing];
    self.view.typingAttributes=@{NSFontAttributeName:[UIFont monospacedSystemFontOfSize:16 weight:UIFontWeightRegular],NSForegroundColorAttributeName:ink};
}
- (void)textViewDidChange:(UITextView *)view {
    [self highlight];
    [self.delegate textDidChange:[NSNotification notificationWithName:@"NSTextDidChangeNotification" object:self]];
}
- (void)scrollViewDidScroll:(UIScrollView *)scroll { [self.gutter setNeedsDisplay]; }
@end
