/* The second program of the test (this Mac): an exception that nothing catches, with a reason in Chinese (that of
   Notes in v258 was).  The library must say the exception's name, its reason byte by byte as escapes and its call
   stack, and the program must still end by SIGABRT. */
#import <Foundation/Foundation.h>
#include <pthread.h>
#include <unistd.h>

__attribute__((noinline)) static void
pong_thrower(void)
{
	[NSException raise:@"PongTestException" format:@"在备忘录里归档这个对象"];
}

int
main(void)
{
	usleep(2000000);        /* after the library has chained its handler over the one Foundation sets */
	pong_thrower();
	return 0;
}
