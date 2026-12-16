#import "Archive.h"
#import <zlib.h>

static void u16(NSMutableData *d,uint16_t n){
    uint8_t b[2]={n&255,n>>8}; [d appendBytes:b length:2];
}
static void u32(NSMutableData *d,uint32_t n){ u16(d,n&65535);u16(d,n>>16); }
static void common(NSMutableData *d,NSData *file,NSData *name,uint32_t checksum){
    u16(d,20); u16(d,0x800);u16(d,0);u16(d,0);u16(d,0x21);
    u32(d,checksum);u32(d,(uint32_t)file.length);u32(d,(uint32_t)file.length);
    u16(d,(uint16_t)name.length);u16(d,0);
}
NSData *OrchidArchive(NSData *binary,NSData *info,NSString *product) {
    if (!product.length || [product rangeOfString:@"^[A-Za-z][A-Za-z0-9]{0,39}$" options:NSRegularExpressionSearch].length!=product.length) return nil;
    if (!binary.length || !info.length || binary.length>32*1024*1024 || info.length>65536) return nil;
    NSMutableData *data=[NSMutableData data],*central=[NSMutableData data];
    for (NSString *part in @[@"Info.plist",product]) {
        BOOL executable=[part isEqual:product];
        NSData *file=executable?binary:info;
        NSData *name=[[NSString stringWithFormat:@"Payload/%@.app/%@",product,part] dataUsingEncoding:NSUTF8StringEncoding];
        uint32_t checksum=(uint32_t)crc32(0,file.bytes,(uInt)file.length);
        uint32_t at=(uint32_t)data.length;
        u32(data,0x04034b50);common(data,file,name,checksum);
        [data appendData:name];[data appendData:file];
        u32(central,0x02014b50);u16(central,0x0314);common(central,file,name,checksum);
        u16(central,0);u16(central,0);u16(central,0);
        u32(central,(executable?0100755u:0100644u)<<16);u32(central,at);
        [central appendData:name];
    }
    uint32_t offset=(uint32_t)data.length;
    [data appendData:central];
    u32(data,0x06054b50);u16(data,0);u16(data,0);u16(data,2);u16(data,2);
    u32(data,(uint32_t)central.length);u32(data,offset);u16(data,0);
    return data.copy;
}
