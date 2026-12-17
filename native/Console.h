#pragma once
#import <Foundation/Foundation.h>

// stderr is process-wide. A font fallback on the UI thread can land inside
// a compiler response. Remove only the known UI note with a timestamp and
// this process name. Never match source diagnostics or compiler warnings.
static NSString *orchidConsoleText(NSString *source) {
    if (![source containsString:@"CoreText note:"]) return source;
    static NSRegularExpression *fontNote;
#ifdef ORCHID_REFINED_CONSOLE
    static NSRegularExpression *trailingFontNote;
#endif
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
#ifdef ORCHID_REFINED_CONSOLE
        // Some captures end in the middle of the fixed CoreText message.
        // Recognise only this process, this font and a complete first sentence.
        NSString *fragment=[NSString stringWithFormat:
            @"(?m)^\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}:\\d{2}\\.\\d+(?:[+-]\\d{4})? %@\\[\\d+:[0-9a-fA-F]+\\] CoreText note: "
             "Client requested name \"\\.PingFangUITextSC-Regular\", it will get TimesNewRomanPSMT rather than the intended font\\.([^\\r\\n]*)\\z",name];
        trailingFontNote=[NSRegularExpression regularExpressionWithPattern:fragment options:0 error:NULL];
#endif
    });
    if (!fontNote) return source;
#ifdef ORCHID_REFINED_CONSOLE
    // Test before appending the next tool's target triple. Keep any deviation
    // from the known text, including a warning/error on this same line.
    NSTextCheckingResult *tail=[trailingFontNote firstMatchInString:source options:0 range:NSMakeRange(0,source.length)];
    if (tail) {
        NSString *expected=@" All system UI font access should be through proper APIs such as CTFontCreateUIFontForLanguage() or +[UIFont systemFontOfSize:].";
        NSString *end=[source substringWithRange:[tail rangeAtIndex:1]];
        if (end.length==0 || [expected hasPrefix:end]) source=[source substringToIndex:tail.range.location];
    }
#endif
    return [fontNote stringByReplacingMatchesInString:source options:0 range:NSMakeRange(0,source.length) withTemplate:@""];
}
