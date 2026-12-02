/* A stand-in of XNU's sys/systm.h for the host test of the storm rules: the kernel's printf is kept, and its lines are
   collected for the test. */
#pragma once
#include <stdarg.h>
#include <stddef.h>
int storm_printf(const char *format, ...);
#define printf storm_printf
