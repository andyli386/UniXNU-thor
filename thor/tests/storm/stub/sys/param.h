/* A stand-in of XNU's sys/param.h for the host test of the storm rules: the header of the host comes next, for what the
   host's own headers ask of it. */
#pragma once
#ifndef MAXCOMLEN
#define MAXCOMLEN 16
#endif
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include_next <sys/param.h>
