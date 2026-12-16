// Implement just the two declared connections our AppKit sample uses.
// Read a build-time projection of its own compiled nib, never user input.
@implementation NSMenu (Studio)
- (NSInteger)numberOfItems {return self.items.count;}
- (NSMenuItem *)itemAtIndex:(NSInteger)i {return i>=0 && i<self.items.count?self.items[i]:nil;}
- (void)performActionForItemAtIndex:(NSInteger)index {
    NSMenuItem *item=[self itemAtIndex:index];
    fireAction(item.target,item.action,item);
}
@end
@implementation NSMenuItem (Studio)
- (NSString *)keyEquivalent {return self.representedObject;}
@end
@protocol StudioFiles <NSObject>
- (void)setFileCommands:(NSMenu *)menu;
@end
static id readStudioMenu(NSString *nib) {
    if (![nib isEqual:@"MainMenu"]) return nil;
    NSString *file=[NSBundle.mainBundle pathForResource:nib ofType:@"plist"];
    NSDictionary *record=file?[NSDictionary dictionaryWithContentsOfFile:file]:nil;
    if (![record[@"outlet"] isEqual:@"fileCommands"] || ![record[@"delegate"] isEqual:@"StudioMenuDelegate"]) return nil;
    id<StudioFiles> delegate=[NSClassFromString(record[@"delegate"]) new];
    if (![delegate respondsToSelector:@selector(setFileCommands:)]) return nil;
    NSMenu *menu=[[NSMenu alloc] initWithTitle:record[@"title"]];
    for (NSDictionary *it in record[@"items"]) {
        NSString *action=it[@"action"];
        if (![@[@"openSample:",@"countLines:"] containsObject:action]) return nil;
        SEL sel=NSSelectorFromString(action);
        if (![delegate respondsToSelector:sel]) return nil;
        NSMenuItem *cmd=[menu addItemWithTitle:it[@"title"] action:sel keyEquivalent:it[@"key"]];
        cmd.representedObject=it[@"key"];cmd.target=delegate;
    }
    if (menu.items.count!=2) return nil;
    [delegate setFileCommands:menu];
    NSLog(@"MENU_LOADED %@ %@",nib,record[@"title"]);
    return delegate;
}
