/* A stand-in of XNU's kern/clock.h for the host test of the storm rules. */
#pragma once
#include <stdint.h>
void absolutetime_to_nanoseconds(uint64_t ticks, uint64_t *nanoseconds);
