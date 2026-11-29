/* Host test of the thread sampler (this Mac).  A thread named pong.burn runs a chain of three calls down to a loop
   for nine seconds; short-lived threads come and go meanwhile.  run.sh reads what the library reports and compares
   it with this.  The three functions are external so that dladdr of this Mac names them. */
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

#define BURN_MS 9000

__attribute__((noinline)) void pong_burn_leaf(volatile unsigned *counter);
__attribute__((noinline)) void pong_burn_three(volatile unsigned *counter);
__attribute__((noinline)) void pong_burn_one(volatile unsigned *counter);

static long long
milliseconds(void)
{
	struct timespec now;
	clock_gettime(CLOCK_MONOTONIC, &now);
	return (long long)now.tv_sec * 1000 + now.tv_nsec / 1000000;
}

void
pong_burn_leaf(volatile unsigned *counter)
{
	for (unsigned i = 0; i < 24000000; ++i) {
		*counter = *counter + 1;
	}
}

void
pong_burn_three(volatile unsigned *counter)
{
	pong_burn_leaf(counter);
}

void
pong_burn_one(volatile unsigned *counter)
{
	pong_burn_three(counter);
}

struct burn {
	volatile unsigned counter;
	long long until;
};

static void *
burner(void *argument)
{
	struct burn *burn = argument;
	pthread_setname_np("pong.burn");
	while (milliseconds() < burn->until) {
		pong_burn_one(&burn->counter);
	}
	return NULL;
}

static void *
fleeting(void *argument)
{
	(void)argument;
	usleep(30000);
	return NULL;
}

int
main(void)
{
	struct burn burn;
	burn.counter = 0;
	burn.until = milliseconds() + BURN_MS;
	pthread_t thread;
	if (pthread_create(&thread, NULL, burner, &burn) != 0) {
		fprintf(stderr, "the burning thread could not be made\n");
		return 1;
	}
	for (unsigned i = 0; i < BURN_MS / 100; ++i) {
		pthread_t other;
		if (pthread_create(&other, NULL, fleeting, NULL) == 0) {
			pthread_detach(other);
		}
		usleep(100000);
	}
	pthread_join(thread, NULL);
	printf("the burning thread added %u\n", burn.counter);
	return 0;
}
