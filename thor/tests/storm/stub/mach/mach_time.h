/* A stand-in of XNU's mach/mach_time.h for the host test of the storm rules. */
#pragma once
#include <stdint.h>
uint64_t mach_absolute_time(void);
