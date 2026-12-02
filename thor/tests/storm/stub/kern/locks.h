/* A stand-in of XNU's kern/locks.h for the host test of the storm rules: a mutex that counts, and knows when it is let go
   without being held. */
#pragma once
typedef struct { int held; } lck_mtx_t;
typedef struct { int unused; } lck_grp_t;
typedef struct { int unused; } lck_attr_t;
#define LCK_MTX_DECLARE_ATTR(name, grp, attr) static lck_mtx_t name
extern unsigned storm_locks_taken;
void lck_mtx_lock(lck_mtx_t *mutex);
void lck_mtx_unlock(lck_mtx_t *mutex);
