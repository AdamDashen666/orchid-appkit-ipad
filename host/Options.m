// Only on the disposable Apple Silicon host. Inspect and skip optional downloads.
// Never press install/download/agree or act on license, authorization or privacy UI.
#import <AppKit/AppKit.h>
#import <ApplicationServices/ApplicationServices.h>
#import "Panel.h"
static NSString *label(AXUIElementRef el) {
    for (NSString *key in @[@"AXTitle",@"AXDescription"]) {
        id s=field(el,(__bridge CFStringRef)key);
        if ([s isKindOfClass:NSString.class] && [s length]) return s;
    }
    return @"";
}
static void controls(AXUIElementRef element,NSMutableArray *list,int depth,int *budget) {
    if (depth>15 || --*budget<0) return;
    NSString *role=field(element,kAXRoleAttribute);
    if ([role isEqual:@"AXButton"] || [role isEqual:@"AXCheckBox"] || [role isEqual:@"AXRadioButton"]) [list addObject:(__bridge id)element];
    for (id e in field(element,kAXChildrenAttribute)) {
        if(*budget<=0) break;
        controls((__bridge AXUIElementRef)e,list,depth+1,budget);
    }
}
int main(int argc,char **argv) { @autoreleasepool {
    if(argc!=3 || ![NSProcessInfo.processInfo.environment[@"GITHUB_ACTIONS"] isEqual:@"true"] || !AXIsProcessTrusted()) return 2;
    pid_t pid=atoi(argv[1]);
    if (![[NSRunningApplication runningApplicationWithProcessIdentifier:pid].bundleIdentifier isEqual:@"com.apple.dt.Xcode"]) return 3;
    AXUIElementRef app=AXUIElementCreateApplication(pid);
    NSArray *windows=field(app,kAXWindowsAttribute);
    NSDictionary *panel=classifyPanel(pid);
    NSMutableArray *available=[NSMutableArray array];
    NSString *action=@"observe";
    int result=-1;
    if(windows.count==1 && [panel[@"windows"] count]==1) {
        NSArray *labels=panel[@"windows"][0][@"labels"];
        BOOL component=[labels containsObject:@"AXStaticText-components"] && !strcmp(argv[2],"components");
        BOOL intelligence=[labels containsObject:@"AXStaticText-intelligence"] && [labels containsObject:@"AXStaticText-later"] &&
            [labels containsObject:@"AXStaticText-settings"] && [panel[@"windows"][0][@"roles"][@"AXRadioButton"] intValue]==3;
        for (NSString *s in labels) if ([s hasSuffix:@"-license"] || [s hasSuffix:@"-privacy"] ||
           [s hasSuffix:@"-agree"] || [s hasSuffix:@"-sign in"]) component=intelligence=NO;
        int budget=160;
        NSMutableArray *items=[NSMutableArray new];
        controls((__bridge AXUIElementRef)windows.firstObject,items,0,&budget);
        id optional=nil,skip=nil,deny=nil,proceed=nil;
        BOOL denied=NO,other=NO;
        int radios=0;
        BOOL install=NO;
        for(id raw in items) {
            AXUIElementRef el=(__bridge AXUIElementRef)raw;
            BOOL enabled=[field(el,kAXEnabledAttribute) boolValue];
            BOOL check=[field(el,kAXRoleAttribute) isEqual:@"AXCheckBox"];
            BOOL radio=[field(el,kAXRoleAttribute) isEqual:@"AXRadioButton"];
            BOOL checked=(check||radio) && [field(el,kAXValueAttribute) boolValue];
            NSString *title=label(el);
            if (title.length>100 || [title rangeOfCharacterFromSet:[NSCharacterSet characterSetWithCharactersInString:@"@/\\"]].location!=NSNotFound) title=@"";
            if (intelligence && !component) {
                [available addObject:@{@"type":radio?@"radio":@"button",@"name":title,@"checked":@(checked),@"enabled":@(enabled)}];
                if (radio) {
                    radios++;
                    if ([title isEqual:@"Never, External agents can’t use tools in Xcode."] && enabled) {
                        deny=raw;
                        denied=checked;
                    } else if (checked) other=YES;
                } else if (enabled && !check && [title isEqual:@"Continue"]) proceed=raw;
                continue;
            }
            if (!component || radio) continue;
            [available addObject:@{@"type":check?@"option":@"button",@"name":title,@"checked":@(checked),@"enabled":@(enabled)}];
            if(!enabled) continue;
            if(!check && [title localizedCaseInsensitiveContainsString:@"install"]) install=YES;
            if(!check && [@[@"Skip",@"Not Now",@"Later",@"Skip for Now",@"Continue"] containsObject:title]) skip=raw;
            if(check && checked && ([title localizedCaseInsensitiveContainsString:@"predictive"] ||
                [title hasPrefix:@"iOS"] || [title hasPrefix:@"watchOS"] || [title hasPrefix:@"tvOS"] ||
                [title hasPrefix:@"visionOS"] || (!title.length && [labels containsObject:@"AXStaticText-simulator"] &&
                    [labels containsObject:@"AXStaticText-iOS"] && [labels containsObject:@"AXStaticText-macOS"]))) optional=raw;
        }
        id chosen=skip ?: (install?optional:nil);
        if(component && chosen) {
            action=[@"Press " stringByAppendingString:label((__bridge AXUIElementRef)chosen)];
            result=AXUIElementPerformAction((__bridge AXUIElementRef)chosen,kAXPressAction);
        } else if (intelligence && radios==3 && deny && proceed) {
            // One action per observation. Re-read the three options in a separate invocation.
            if (!strcmp(argv[2],"deny") && !denied) {
                action=@"Select Never";
                result=AXUIElementPerformAction((__bridge AXUIElementRef)deny,kAXPressAction);
            } else if ((!strcmp(argv[2],"verify") || !strcmp(argv[2],"deny")) && denied && !other) {
                action=@"Confirm Never";
                result=AXUIElementPerformAction((__bridge AXUIElementRef)proceed,kAXPressAction);
            }
        }
    }
    CFRelease(app);
    NSData *data=[NSJSONSerialization dataWithJSONObject:@{@"count":@(windows.count),@"action":action,@"result":@(result),@"available":available} options:0 error:nil];
    fwrite(data.bytes,1,data.length,stdout);
    return 0;
}}
