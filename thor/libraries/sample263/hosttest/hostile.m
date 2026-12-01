/* The eighth program of the host test of the library of v263 (this Mac), v273: what is thrown is not always one of
   Apple's own exceptions with a dictionary of strings under it.  The mode is the first argument.  Until v272 the
   library sorted the keys of a userInfo by compare: (a key may not answer it), read as an error anything that
   answered domain and code (and the answer to domain as a string, whatever it was), asked the userInfo for allKeys
   as if it were a dictionary, and sent name and reason to whatever was thrown: each of these throws in the handler of
   an exception, where nothing catches, and the process ends without its lines.  The library must say what it can and
   the program must still end by SIGABRT.
     keys    a key that compares not, a key without letters (said last, by its class), a false error whose domain is a
             number, NSNull, a number, an error whose own userInfo holds things that are not errors; the exception is
             named with Chinese letters
     long    sixteen entries of 143 letters: three lines, the last one counting what was not written
     array   a userInfo that is an array
     object  an object that is not an exception is thrown, of a class made at run time with Chinese letters in its
             name */
#import <Foundation/Foundation.h>
#include <objc/message.h>
#include <objc/runtime.h>
#include <string.h>
#include <unistd.h>

/* a key that answers no compare: */
@interface PongKey : NSObject <NSCopying>
@property (nonatomic) unsigned number;
@end

@implementation PongKey
- (NSString *)description
{
	return [NSString stringWithFormat:@"pong.key.%u", self.number];
}

- (id)copyWithZone:(NSZone *)zone
{
	(void)zone;
	return self;
}
@end

/* a key without letters: its description is nil */
@interface PongMuteKey : NSObject <NSCopying>
@end

@implementation PongMuteKey
- (NSString *)description
{
	return nil;
}

- (id)copyWithZone:(NSZone *)zone
{
	(void)zone;
	return self;
}
@end

/* answers domain and code, and is no error: its domain is a number */
@interface PongFakeError : NSObject
- (NSNumber *)domain;
- (NSInteger)code;
@end

@implementation PongFakeError
- (NSNumber *)domain { return @42; }
- (NSInteger)code { return 7; }
- (NSString *)description { return @"a fake error"; }
@end

/* what the class made at run time answers to description */
static id
thrown_description(id self, SEL command)
{
	(void)self; (void)command;
	return @"an object that is not an exception";
}

__attribute__((noinline)) static void
pong_throw(id object)
{
	@throw object;
}

int
main(int argc, const char *argv[])
{
	const char *mode = argc > 1 ? argv[1] : "";
	usleep(2000000);        /* after the library has chained its handler over the one Foundation sets */
	if (!strcmp(mode, "array")) {
		pong_throw(@[@"one"]);
	} else if (!strcmp(mode, "object")) {
		Class thrown = objc_allocateClassPair([NSObject class], "PongThrown备忘录", 0);
		class_addMethod(thrown, @selector(description), (IMP)thrown_description, "@@:");
		objc_registerClassPair(thrown);
		pong_throw([[thrown alloc] init]);
	}
	NSMutableDictionary *info = [NSMutableDictionary dictionary];
	if (!strcmp(mode, "long")) {
		NSMutableString *value = [NSMutableString stringWithString:@"value of the entry"];
		while (value.length < 140) {
			[value appendString:@"x"];
		}
		for (unsigned i = 0; i < 16; ++i) {
			info[[NSString stringWithFormat:@"pong-%02u", i]] = [NSString stringWithFormat:@"%02u %@", i, value];
		}
	} else {
		PongKey *key = [[PongKey alloc] init];
		key.number = 1;
		NSError *outer = [NSError errorWithDomain:@"PongUnder" code:91 userInfo:@{
			@"NSUnderlyingErrorKey" : @"not an error",
			@"NSDebugDescription" : @"the debug text",
			NSLocalizedDescriptionKey : @"outer description",
			NSLocalizedFailureReasonErrorKey : @"outer reason",
		}];
		info[@"NSUnderlyingErrorKey"] = [NSError errorWithDomain:@"PongOuter" code:5 userInfo:nil];
		info[@"pong-fake"] = [[PongFakeError alloc] init];
		info[@"pong-note"] = @"a note in Chinese: 备忘录";
		info[@"pong-null"] = [NSNull null];
		info[@"pong-number"] = @3851;
		info[key] = @"the value of a key that compares not";
		info[@"pong.under"] = outer;
		info[[[PongMuteKey alloc] init]] = @"the value of a key without letters";
	}
	pong_throw([NSException exceptionWithName:@"Pong备忘录Exception" reason:@"hostile" userInfo:info]);
	return 0;
}
