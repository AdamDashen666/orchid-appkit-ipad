// Read a bounded set of controls on a fresh runner. Do not request a TCC grant.
// No source text, paths or arbitrary UI titles are returned to the build log.
static id field(AXUIElementRef element,CFStringRef name) {
    CFTypeRef value=NULL;
    AXError rc=AXUIElementCopyAttributeValue(element,name,&value);
    return rc==kAXErrorSuccess?CFBridgingRelease(value):nil;
}
static void inspect(AXUIElementRef el,int depth,int *budget,NSMutableDictionary *counts,NSMutableSet *keywords) {
    if (!el || depth>14 || --*budget<0) return;
    NSString *role=field(el,kAXRoleAttribute);
    if (!role) return;
    counts[role]=@([counts[role] intValue]+1);
    if ([role isEqual:@"AXTextArea"]) {
        // Return matches for two project fixtures only. No arbitrary text or file paths in the output.
        NSString *s=field(el,kAXValueAttribute);
        if ([s isKindOfClass:NSString.class] && s.length<1024) {
            if ([s containsString:@"let hikes = [4, 7, 12, 19]"] && [s containsString:@"totalDistance(hikes)"])
                [keywords addObject:@"sample-main-swift"];
            if ([s containsString:@"func totalDistance(_ distances: [Int])"] && [s containsString:@"distances.reduce(0, +)"])
                [keywords addObject:@"sample-distance-swift"];
            if ([keywords containsObject:@"sample-main-swift"] || [keywords containsObject:@"sample-distance-swift"]) {
                id selected=field(el,kAXSelectedTextRangeAttribute);
                CFRange range={0,0};
                if (selected && CFGetTypeID((__bridge CFTypeRef)selected)==AXValueGetTypeID() &&
                    AXValueGetValue((__bridge AXValueRef)selected,kAXValueCFRangeType,&range) &&
                    range.location>=0 && range.location<=s.length) {
                    NSUInteger line=[[s substringToIndex:range.location] componentsSeparatedByString:@"\n"].count;
                    [keywords addObject:[NSString stringWithFormat:@"sample-cursor-line-%lu",(unsigned long)line]];
                }
            }
        }
        return;
    }
    if ([role isEqual:@"AXTextField"]) return;
    NSArray *terms=@[@"install",@"download",@"components",@"license",@"agree",@"privacy",@"new in xcode",
        @"get started",@"start developing",@"choose",@"skip",@"cancel",@"continue",@"done",@"later",
        @"open",@"don't show",@"welcome",@"settings",@"account",@"sign in",@"quit",@"simulator",
        @"platform support",@"macOS",@"iOS",@"intelligence",@"completion",@"submit",@"project",
        @"model",@"confirm",@"allow",@"close",@"finish",@"developer",@"optional",@"predictive",@"update"];
    for (NSString *key in @[@"AXTitle",@"AXDescription",@"AXValue"]) {
        id value=field(el,(__bridge CFStringRef)key);
        if (![value isKindOfClass:NSString.class]) continue;
        for (NSString *word in terms) {
            if ([value localizedCaseInsensitiveContainsString:word])
                [keywords addObject:[role stringByAppendingFormat:@"-%@",word]];
        }
    }
    for (id child in field(el,kAXChildrenAttribute)) {
        if (*budget<=0) break;
        inspect((__bridge AXUIElementRef)child,depth+1,budget,counts,keywords);
    }
}
static NSDictionary *classifyPanel(pid_t pid) {
    if (!AXIsProcessTrusted() || ![NSProcessInfo.processInfo.environment[@"GITHUB_ACTIONS"] isEqual:@"true"]
         || ![[NSRunningApplication runningApplicationWithProcessIdentifier:pid].bundleIdentifier isEqual:@"com.apple.dt.Xcode"])
        return @{};
    AXUIElementRef app=AXUIElementCreateApplication(pid);
    AXUIElementSetMessagingTimeout(app,.4);
    NSArray *list=field(app,kAXWindowsAttribute);
    NSMutableArray *windows=[NSMutableArray array];
    for (id window in list) {
        NSMutableDictionary *roles=[NSMutableDictionary dictionary];
        NSMutableSet *words=[NSMutableSet set];
        int budget=175;
        inspect((__bridge AXUIElementRef)window,0,&budget,roles,words);
        [windows addObject:@{@"roles":roles,@"labels":[words.allObjects sortedArrayUsingSelector:@selector(compare:)]}];
        if (windows.count>=3) break;
    }
    CFRelease(app);
    return @{@"windows":windows};
}
