// App extension for a simulator packaging control. Never receives files.
#import <UIKit/UIKit.h>
@interface OrchidShareControl : UIViewController
@end
@implementation OrchidShareControl
- (void)viewDidAppear:(BOOL)animated {
    [super viewDidAppear:animated];
    [self.extensionContext completeRequestReturningItems:@[] completionHandler:nil];
}
@end
