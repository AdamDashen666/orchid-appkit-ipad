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
        puts("CONSOLE_DIAGNOSTICS_PASS 10");
    }
    return 0;
}
