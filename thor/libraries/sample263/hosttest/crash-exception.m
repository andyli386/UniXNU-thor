/* The second program of the test (this Mac): an exception that nothing catches, with a reason in Chinese (that of
   Notes in v258 was).  The library must say the exception's name, its reason byte by byte as escapes and its call
   stack, and the program must still end by SIGABRT. */
#import <Foundation/Foundation.h>
#include <pthread.h>
#include <unistd.h>

__attribute__((noinline)) static void
pong_thrower(void)
{
	/* v271: an error under the exception, as under the one that ends Notes (a sentence of reason only), and a second
	 * entry whose text is in Chinese: the library says the domain, the code, the description, the reason, the debug
	 * description and every other entry, each letter outside the lower code page as an escape */
	NSError *under = [NSError errorWithDomain:@"PongTestDomain" code:3851 userInfo:@{
		@"NSDebugDescription" : @"property list written with an object of class PongTest",
		NSLocalizedDescriptionKey : @"the data could not be written because its format is incorrect",
		NSLocalizedFailureReasonErrorKey : @"a PongTest object was in the property list",
	}];
	[[NSException exceptionWithName:@"PongTestException" reason:@"在备忘录里归档这个对象"
	                              userInfo:@{ @"pong-note" : @"a note in Chinese: 备忘录", @"NSUnderlyingErrorKey" : under }] raise];
}

int
main(void)
{
	usleep(2000000);        /* after the library has chained its handler over the one Foundation sets */
	pong_thrower();
	return 0;
}
