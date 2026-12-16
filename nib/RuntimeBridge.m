// This parser accepts our signed lab menu only. It never instantiates arbitrary
// archive classes, evaluates dynamic selectors, or touches Apple resources.
static NSDictionary *runtimeMenu(NSString *name) {
    NSURL *url=[NSBundle.mainBundle URLForResource:name withExtension:@"nib"];
    NSData *data=url?[NSData dataWithContentsOfURL:url options:NSDataReadingMappedIfSafe error:NULL]:nil;
    OrchidMenu model={0};
    if (!data || !orchidReadMenu(data.bytes,data.length,&model)) {
        NSLog(@"RUNTIME_NIB_REJECTED");
        return nil;
    }
    NSString *title=[NSString stringWithUTF8String:model.title];
    if (!title.length) return nil;
    NSMutableArray *items=[NSMutableArray array];
    for (int i=0;i<2;i++) {
        OrchidCommand *command=&model.commands[i];
        NSString *key=[NSString stringWithUTF8String:command->key];
        NSString *label=[NSString stringWithUTF8String:command->title];
        NSString *action=[NSString stringWithUTF8String:command->action];
        if (!key.length || !label.length || !action.length) return nil;
        [items addObject:@{@"title":label,@"key":key,@"action":action}];
    }
    NSLog(@"RUNTIME_NIB_DECODED %lu %@ %@ %@",(unsigned long)data.length,title,items[0][@"title"],items[1][@"title"]);
    return @{@"title":title,@"delegate":@"StudioMenuDelegate",@"outlet":@"fileCommands",@"items":items};
}
