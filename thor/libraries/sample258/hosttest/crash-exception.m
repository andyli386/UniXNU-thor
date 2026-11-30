/* The second program of the test (this Mac): an exception that nothing catches.  The library must say the exception's
   name, reason and call stack, and the program must still end by SIGABRT. */
#import <Foundation/Foundation.h>
#include <pthread.h>
#include <unistd.h>

__attribute__((noinline)) static void
pong_thrower(void)
{
	[NSException raise:@"PongTestException" format:@"the reason of the test"];
}

int
main(void)
{
	usleep(2000000);        /* after the library has chained its handler over the one Foundation sets */
	pong_thrower();
	return 0;
}
