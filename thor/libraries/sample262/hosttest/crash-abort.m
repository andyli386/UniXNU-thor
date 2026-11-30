/* The third program of the test (this Mac): a call of abort.  The library must say the frames of the thread, and the
   program must still end by SIGABRT. */
#include <pthread.h>
#include <stdlib.h>
#include <unistd.h>

__attribute__((noinline)) static void
pong_aborter(void)
{
	abort();
}

int
main(void)
{
	usleep(2000000);
	pong_aborter();
	return 0;
}
