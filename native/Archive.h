#import <Foundation/Foundation.h>

// Two-entry, stored ZIP32 with POSIX modes. Only validated product names.
// No process launch, no signing operation, no on-device loading of the output.
NSData *OrchidArchive(NSData *binary,NSData *info,NSString *product);
