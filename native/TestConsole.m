#import "Console.h"
#include <stdio.h>
int main(void) {
    @autoreleasepool {
        NSString *prefix=[NSString stringWithFormat:@"2026-01-01 11:23:00.001 %@[121:bc0a] CoreText note: ",NSProcessInfo.processInfo.processName];
        NSString *note=[prefix stringByAppendingString:@"Client requested name \".A\", falling back. Use API or [UIFont systemFontOfSize:].\n"];
        NSString *follow=[prefix stringByAppendingString:@"Set a breakpoint on CTFontLogSystemFontNameRequest to debug.\n"];
        NSString *before=@"Score.swift:1:7: error: cannot convert value\n";
        NSString *after=@"Canvas.swift:2: warning: CoreText note: sample\n";
        NSString *keep=[before stringByAppendingString:after];
        for (NSString *noise in @[note,follow,[note stringByAppendingString:follow]]) {
            NSString *full=[NSString stringWithFormat:@"%@%@%@",before,noise,after];
            if (![orchidConsoleText(full) isEqual:keep]) return 1;
        }
        for (NSString *verbatim in @[before,after,@"",prefix,[@"let sample = " stringByAppendingString:note],
            [prefix stringByAppendingString:@"an unknown note\n"],[prefix stringByAppendingString:@"Client requested name X\n"]])
            if (![orchidConsoleText(verbatim) isEqual:verbatim]) return 2;
#ifdef ORCHID_REFINED_CONSOLE
        NSString *message=@"Client requested name \".PingFangUITextSC-Regular\", it will get TimesNewRomanPSMT rather than the intended font. All system UI font access should be through proper APIs such as CTFontCreateUIFontForLanguage() or +[UIFont systemFontOfSize:].";
        NSString *actual=[NSString stringWithFormat:@"2026-12-17 16:46:03.185 %@[27354:77743] CoreText note: %@",NSProcessInfo.processInfo.processName,message];
        NSString *line=[actual stringByAppendingString:@"\n"];
        for (NSString *noise in @[line,[line stringByAppendingString:follow],
            [actual stringByAppendingString:@"\r\n"],
            [line stringByReplacingOccurrencesOfString:@".185 " withString:@".185+0000 "]]) {
            NSString *full=[NSString stringWithFormat:@"%@%@%@",before,noise,after];
            if (![orchidConsoleText(full) isEqual:keep]) return 3;
        }
        if (orchidConsoleText(actual).length!=0) return 4;
        for (NSString *verbatim in @[[actual stringByAppendingString:@" error: diagnostic\n"],
            [actual stringByReplacingOccurrencesOfString:NSProcessInfo.processInfo.processName withString:@"AnotherProcess"],
            [@"warning: " stringByAppendingString:line],
            [actual stringByReplacingOccurrencesOfString:@"+[UIFont" withString:@"-[UIFont"]])
            if (![orchidConsoleText(verbatim) isEqual:verbatim]) return 5;
        NSString *cut=[actual substringToIndex:NSMaxRange([actual rangeOfString:@" All sy"])];
        for (NSString *partial in @[cut,[actual substringToIndex:actual.length-2],
            [actual substringToIndex:[actual rangeOfString:@" All sy"].location],
            [actual substringToIndex:NSMaxRange([actual rangeOfString:@" CTFontCreate"])]]) {
            if (![orchidConsoleText([before stringByAppendingString:partial]) isEqual:before]) return 6;
        }
        if (![orchidConsoleText([line stringByAppendingString:cut]) isEqual:@""]) return 7;
        for (NSString *verbatim in @[[cut stringByAppendingString:@" error: diagnostic"],
            [cut stringByAppendingString:@"\n"], [cut stringByAppendingString:after],
            [cut stringByReplacingOccurrencesOfString:@"PingFang" withString:@"Unknown"],
            [cut stringByReplacingOccurrencesOfString:NSProcessInfo.processInfo.processName withString:@"AnotherProcess"],
            [@"warning: " stringByAppendingString:cut]])
            if (![orchidConsoleText(verbatim) isEqual:verbatim]) return 8;
        puts("CONSOLE_DIAGNOSTICS_PASS 30");
#else
        puts("CONSOLE_DIAGNOSTICS_PASS 10");
#endif
    }
    return 0;
}
