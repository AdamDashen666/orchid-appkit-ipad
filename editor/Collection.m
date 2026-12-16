#import "Collection.h"

@interface OrchidCollection () <NSXMLParserDelegate>
@property(nonatomic) NSUInteger elements;
@property(nonatomic) BOOL invalid, started;
@property(nonatomic,strong) NSMutableArray<NSString *> *folders;
@property(nonatomic,strong) NSMutableArray<NSString *> *projects;
@property(nonatomic,strong) NSMutableSet<NSString *> *keys;
@end

@implementation OrchidCollection
static BOOL relative(NSString *path) {
    if (path.length>800 || path.isAbsolutePath || [path hasPrefix:@"~"] ||
        [path rangeOfCharacterFromSet:NSCharacterSet.controlCharacterSet].location!=NSNotFound ||
        [path rangeOfCharacterFromSet:[NSCharacterSet characterSetWithCharactersInString:@"\\:$%"]].location!=NSNotFound)
        return NO;
    if (path.length) {
        for (NSString *part in [path componentsSeparatedByString:@"/"])
            if (!part.length || [part hasPrefix:@"."] || [part hasPrefix:@"~"]) return NO;
    }
    return YES;
}
+ (NSArray<NSString *> *)projects:(NSData *)data {
    if (!data.length || data.length>131072 || memchr(data.bytes,0,data.length)) return nil;
    NSString *text=[[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
    // Accept UTF-8 XML only. Do not process DTDs, entities, external references or XInclude.
    if (!text || [text rangeOfString:@"<!DOCTYPE" options:NSCaseInsensitiveSearch].location!=NSNotFound ||
        [text rangeOfString:@"<!ENTITY" options:NSCaseInsensitiveSearch].location!=NSNotFound ||
        [text rangeOfString:@"(?i)encoding\\s*=\\s*['\"](?!utf-8['\"])" options:NSRegularExpressionSearch].location!=NSNotFound) return nil;
    NSXMLParser *parser=[[NSXMLParser alloc] initWithData:data];
    OrchidCollection *reader=[OrchidCollection new];
    reader.projects=[NSMutableArray array];
    reader.folders=[NSMutableArray array];
    reader.keys=[NSMutableSet set];
    parser.shouldResolveExternalEntities=NO;
    parser.externalEntityResolvingPolicy=NSXMLParserResolveExternalEntitiesNever;
    parser.delegate=reader;
    if (![parser parse] || reader.invalid || !reader.started || reader.folders.count || !reader.projects.count) return nil;
    return [reader.projects copy];
}
- (void)reject:(NSXMLParser *)parser {
    self.invalid=YES;
    [parser abortParsing];
}
- (void)parser:(NSXMLParser *)parser didStartElement:(NSString *)element namespaceURI:(NSString *)uri
 qualifiedName:(NSString *)q attributes:(NSDictionary<NSString *,NSString *> *)attributes {
    if (++_elements>96 || self.folders.count>=10 || attributes.count>10) { [self reject:parser];return; }
    if (!self.folders.count) {
        if (self.started || ![element isEqual:@"Workspace"] || ![attributes[@"version"] isEqual:@"1.0"]) { [self reject:parser];return; }
        self.started=YES;
        [self.folders addObject:@""];
        return;
    }
    NSString *folder=self.folders.lastObject;
    BOOL file=[element isEqual:@"FileRef"];
    if ([folder isEqual:@"#file"] || (!file && ![element isEqual:@"Group"])) { [self reject:parser];return; }
    NSString *loc=attributes[@"location"];
    if (!loc && !file) loc=@"group:";
    BOOL fromGroup=[loc hasPrefix:@"group:"];
    if (!fromGroup && ![loc hasPrefix:@"container:"]) { [self reject:parser];return; }
    NSString *part=[loc substringFromIndex:fromGroup?6:10];
    if (!relative(part) || (file && !part.length)) { [self reject:parser];return; }
    NSString *base=fromGroup?folder:@"";
    NSString *path=!part.length?base:(base.length?[base stringByAppendingPathComponent:part]:part);
    if (!relative(path) || path.pathComponents.count>12) { [self reject:parser];return; }
    if (file) {
        NSString *identity=path.precomposedStringWithCanonicalMapping.lowercaseString;
        if (![identity.pathExtension isEqual:@"xcodeproj"] || [self.keys containsObject:identity] || self.projects.count>=16) {
            [self reject:parser];return;
        }
        [self.keys addObject:identity];
        [self.projects addObject:path];
        [self.folders addObject:@"#file"];
    } else {
        if ([path isEqual:@"#file"]) { [self reject:parser];return; }
        [self.folders addObject:path];
    }
}
- (void)parser:(NSXMLParser *)parser foundCharacters:(NSString *)text {
    if ([text stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet].length) [self reject:parser];
}
- (void)parser:(NSXMLParser *)parser foundCDATA:(NSData *)data { [self reject:parser]; }
- (void)parser:(NSXMLParser *)parser foundProcessingInstructionWithTarget:(NSString *)target data:(NSString *)data { [self reject:parser]; }
- (void)parser:(NSXMLParser *)parser didEndElement:(NSString *)name namespaceURI:(NSString *)uri qualifiedName:(NSString *)q {
    if (!self.folders.count) { [self reject:parser];return; }
    [self.folders removeLastObject];
}
@end
