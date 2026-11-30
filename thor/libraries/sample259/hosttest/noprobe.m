/* The second program of the host test of v257 (this Mac): the library is put into a process that has none of the
   classes of the keyboard's views; it must say that nothing is wrapped, must not read anything, and must end well. */
#import <Foundation/Foundation.h>
#include <dispatch/dispatch.h>
#include <stdio.h>
#include <stdlib.h>

int
main(void)
{
	dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 1500 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^(void) {
		printf("probless: no class of the keyboard's views is in this process; the program ends\n");
		fflush(stdout);
		exit(0);
	});
	dispatch_main();
	return 0;
}
