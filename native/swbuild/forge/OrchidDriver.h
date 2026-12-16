#import <Foundation/Foundation.h>
NS_ASSUME_NONNULL_BEGIN
// Registered stages have fixed filenames, flags, outputs and targets.
// No subprocesses, user-supplied arguments or dynamically downloaded code.
BOOL OrchidReadProject(NSString *root);
void OrchidInvokeStage(NSString *root, NSString *stage, void (^finish)(int status,NSString *output));
NS_ASSUME_NONNULL_END
