#pragma once
#import <Foundation/Foundation.h>

// stderr is process-wide. A font fallback on the UI thread can land inside
// a compiler response. Remove only the known UI note with a timestamp and
// this process name. Never match source diagnostics or compiler warnings.
static NSString *orchidConsoleText(NSString *source) {
    if (![source containsString:@"CoreText note:"]) return source;
    static NSRegularExpression *fontNote;
    static dispatch_once_t token;
    dispatch_once(&token,^{
        NSString *name=[NSRegularExpression escapedPatternForString:NSProcessInfo.processInfo.processName];
        NSString *pattern=[NSString stringWithFormat:
#ifdef ORCHID_REFINED_CONSOLE
            @"(?m)^\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}:\\d{2}\\.\\d+(?:[+-]\\d{4})? %@\\[\\d+:[0-9a-fA-F]+\\] CoreText note: "
             "(?:Client requested name [^\\r\\n]* or [+]?\\[UIFont systemFontOfSize:\\]\\.|Set a breakpoint on CTFontLogSystemFontNameRequest to debug\\.)"
             "(?:\\r?\\n|\\z)",name];
#else
            @"(?m)^\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}:\\d{2}\\.\\d+(?:[+-]\\d{4})? %@\\[\\d+:[0-9a-fA-F]+\\] CoreText note: (?:Client requested name [^\\r\\n]* or \\[UIFont systemFontOfSize:\\]\\.|Set a breakpoint on CTFontLogSystemFontNameRequest to debug\\.)\\r?\\n?",name];
#endif
        fontNote=[NSRegularExpression regularExpressionWithPattern:pattern options:0 error:NULL];
    });
    if (!fontNote) return source;
    return [fontNote stringByReplacingMatchesInString:source options:0 range:NSMakeRange(0,source.length) withTemplate:@""];
}
