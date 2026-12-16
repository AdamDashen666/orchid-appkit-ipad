// Compiled only against AppKit. Exercise the real text system, including subclass
// dispatch and range conversions. Keep changes to the project in memory.
@interface OrchidLayout : NSLayoutManager
@end
@implementation OrchidLayout
@end

@interface OrchidStorage : NSTextStorage
@property(nonatomic,strong) NSMutableAttributedString *buffer;
@end
@implementation OrchidStorage
- (instancetype)init {
    if ((self=[super init])) _buffer=[[NSMutableAttributedString alloc] initWithString:@""];
    return self;
}
- (NSString *)string {return self.buffer.string ?: @"";}
- (NSDictionary *)attributesAtIndex:(NSUInteger)i effectiveRange:(NSRangePointer)range {
    return [self.buffer attributesAtIndex:i effectiveRange:range];
}
- (void)replaceCharactersInRange:(NSRange)range withString:(NSString *)s {
    [self.buffer replaceCharactersInRange:range withString:s];
    [self edited:NSTextStorageEditedCharacters range:range changeInLength:(NSInteger)s.length-(NSInteger)range.length];
}
- (void)setAttributes:(NSDictionary<NSAttributedStringKey,id> *)attrs range:(NSRange)r {
    [self.buffer setAttributes:attrs range:r];
    [self edited:NSTextStorageEditedAttributes range:r changeInLength:0];
}
@end

static void richMeasurement(void) {
    NSString *line=@"// café 🍎\nlet total = 250\n";
    NSRange composed=[line rangeOfComposedCharacterSequenceAtIndex:[line rangeOfString:@"🍎"].location];
    expect(composed.length==2,@"UTF-16 composed range");
    NSRange problem=[line rangeOfString:@"250"];
    NSShadow *shadow=[NSShadow new];
    shadow.shadowOffset=NSMakeSize(0,-1);
    shadow.shadowBlurRadius=1;
    shadow.shadowColor=NSColor.systemTealColor;
    NSTextTab *stop=[[NSTextTab alloc] initWithTextAlignment:NSTextAlignmentLeft location:64 options:@{}];
    NSMutableParagraphStyle *style=NSParagraphStyle.defaultParagraphStyle.mutableCopy;
    style.tabStops=@[stop];
    style.lineSpacing=3;
    expect(style.tabStops.firstObject.location==64,@"text tab");
    NSTextList *list=[[NSTextList alloc] initWithMarkerFormat:NSTextListMarkerDisc options:0];
    expect([list markerForItemNumber:1].length>0,@"list marker");
    NSTextAttachment *attachment=[NSTextAttachment new];
    NSAttributedString *attach=[NSAttributedString attributedStringWithAttachment:attachment];
    expect(attach.length==1 && [attach attribute:NSAttachmentAttributeName atIndex:0 effectiveRange:NULL]==attachment,@"attachment");
    NSFont *font=[NSFont monospacedSystemFontOfSize:16 weight:NSFontWeightMedium];
    NSDictionary *base=@{NSFontAttributeName:font,NSParagraphStyleAttributeName:style,NSForegroundColorAttributeName:NSColor.systemTealColor};
    NSDictionary *diag=@{NSUnderlineStyleAttributeName:@(NSUnderlineStyleSingle),NSUnderlineColorAttributeName:NSColor.systemTealColor,
                          NSObliquenessAttributeName:@0.1,NSBaselineOffsetAttributeName:@1,NSShadowAttributeName:shadow,
                          NSBackgroundColorAttributeName:NSColor.systemTealColor,NSLinkAttributeName:[NSURL URLWithString:@"orchid-sample://issue/1"]};
    OrchidStorage *storage=[OrchidStorage new];
    OrchidLayout *layout=[OrchidLayout new];
    NSTextContainer *box=[[NSTextContainer alloc] initWithSize:NSMakeSize(480,260)];
    [storage addLayoutManager:layout];
    [layout addTextContainer:box];
    [storage beginEditing];
    [storage replaceCharactersInRange:NSMakeRange(0,0) withString:line];
    [storage setAttributes:base range:NSMakeRange(0,line.length)];
    [storage addAttributes:diag range:problem];
    [storage endEditing];
    [layout ensureLayoutForTextContainer:box];
    NSRange matched;
    id link=[storage attribute:NSLinkAttributeName atIndex:problem.location effectiveRange:&matched];
    expect([link isEqual:diag[NSLinkAttributeName]] && NSEqualRanges(matched,problem),@"link range");
    NSRange glyphs=[layout glyphRangeForCharacterRange:problem actualCharacterRange:NULL];
    NSRange chars=[layout characterRangeForGlyphRange:glyphs actualGlyphRange:NULL];
    expect(NSEqualRanges(chars,problem) && [layout boundingRectForGlyphRange:glyphs inTextContainer:box].size.width>1,@"diagnostic glyphs");
    [storage replaceCharactersInRange:composed withString:@"果"];
    NSRange shifted=[storage.string rangeOfString:@"250"];
    expect(shifted.location+1==problem.location && [[storage attribute:NSLinkAttributeName atIndex:shifted.location effectiveRange:NULL] isEqual:link],@"composed edit shifted attribute");
    NSError *error=nil;
    // RTF documents are generated from plain text plus a single underline.
    NSMutableAttributedString *doc=[[NSMutableAttributedString alloc] initWithString:@"let total = 375" attributes:@{NSFontAttributeName:font}];
    [doc addAttribute:NSUnderlineStyleAttributeName value:@(NSUnderlineStyleSingle) range:NSMakeRange(12,3)];
    NSData *rtf=[doc dataFromRange:NSMakeRange(0,doc.length) documentAttributes:@{NSDocumentTypeDocumentAttribute:NSRTFTextDocumentType} error:&error];
    expect(rtf.length>20 && !error,@"RTF export");
    NSAttributedString *round=[[NSAttributedString alloc] initWithData:rtf options:@{NSDocumentTypeDocumentAttribute:NSRTFTextDocumentType} documentAttributes:NULL error:&error];
    expect(!error && [round.string isEqual:doc.string] && [[round attribute:NSUnderlineStyleAttributeName atIndex:13 effectiveRange:NULL] integerValue]!=0,@"RTF decode");
    NSLog(@"RICH_RANGE_PASS %lu -> %lu length %lu RTF %lu",(unsigned long)problem.location,(unsigned long)shifted.location,(unsigned long)chars.length,(unsigned long)rtf.length);
}

@interface StudioChange : NSObject
@property(weak) NSTextView *view;
@property(weak) NSTextField *status;
@property(strong) NSUndoManager *history;
@property(copy) NSString *changedWater;
@property BOOL active;
- (void)attach:(NSView *)pane;
- (void)present:(NSString *)path;
@end
@implementation StudioChange
- (instancetype)init {
    if ((self=[super init])) {
        _history=[NSUndoManager new];
        _history.groupsByEvent=NO;
    }
    return self;
}
- (void)attach:(NSView *)pane {
    NSArray *names=@[@"标记数值",@"改为 375",@"撤销",@"重做"];
    NSArray *tags=@[@"locate",@"update",@"undo",@"redo"];
    SEL actions[]={@selector(locate:),@selector(update:),@selector(undo:),@selector(redo:)};
    for (NSUInteger i=0;i<names.count;i++) {
        NSButton *b=[NSButton buttonWithTitle:names[i] target:self action:actions[i]];
        b.identifier=tags[i];
        b.frame=NSMakeRect(22+98*i,136,90,38);
        [pane addSubview:b];
    }
}
- (void)present:(NSString *)path {
    self.active=[path.lastPathComponent isEqual:@"Water.swift"];
    if (self.active && self.changedWater) self.view.string=self.changedWater;
    if (self.active)self.status.stringValue=@"本次会话中的改动保留在内存里";
}
- (NSRange)value {
    if (!self.active)return NSMakeRange(NSNotFound,0);
    NSRange declaration=[self.view.string rangeOfString:@"let milliliters = "];
    if (declaration.location==NSNotFound || NSMaxRange(declaration)+3>self.view.string.length)return NSMakeRange(NSNotFound,0);
    return NSMakeRange(NSMaxRange(declaration),3);
}
- (void)locate:(id)sender {
    NSRange r=self.value;
    if (r.location==NSNotFound) {self.status.stringValue=@"先在左侧打开 Water.swift";return;}
    NSTextStorage *text=self.view.textStorage;
    [text addAttribute:NSUnderlineStyleAttributeName value:@(NSUnderlineStyleSingle) range:r];
    [text addAttribute:NSUnderlineColorAttributeName value:NSColor.systemTealColor range:r];
    [self.view setSelectedRange:r];
    [self.view scrollRangeToVisible:r];
    self.status.stringValue=[NSString stringWithFormat:@"第 3 行  ·  %@ mL  ·  已标记",[text.string substringWithRange:r]];
}
- (void)replaceValue:(NSString *)value {
    NSRange r=self.value;
    if (r.location==NSNotFound)return;
    NSString *old=[self.view.string substringWithRange:r];
    if ([old isEqual:value])return;
    [self.history registerUndoWithTarget:self handler:^(StudioChange *target){ [target replaceValue:old]; }];
    NSTextStorage *storage=self.view.textStorage;
    [storage beginEditing];
    [storage replaceCharactersInRange:r withString:value];
    [storage endEditing];
    self.changedWater=storage.string;
    [self locate:nil];
}
- (void)update:(id)sender {
    if (!self.active) { [self locate:nil];return; }
    [self.history beginUndoGrouping];
    [self replaceValue:@"375"];
    [self.history endUndoGrouping];
}
- (void)undo:(id)sender {if (self.active && self.history.canUndo)[self.history undo];}
- (void)redo:(id)sender {if (self.active && self.history.canRedo)[self.history redo];}
- (void)selfTest {
    [self locate:nil];
    expect(self.view.selectedRange.length==3,@"selection");
    [self update:nil];
    expect([self.view.string containsString:@"milliliters = 375"],@"refactoring");
    [self undo:nil];
    expect([self.view.string containsString:@"milliliters = 250"],@"undo");
    [self redo:nil];
    expect([self.view.string containsString:@"milliliters = 375"],@"redo");
    [self undo:nil];
    [self.history removeAllActions];
    NSLog(@"RICH_UNDO_PASS 250 375 250 375 250");
}
@end
