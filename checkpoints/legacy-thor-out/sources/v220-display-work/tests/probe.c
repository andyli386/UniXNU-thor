#include <stdio.h>
#include <stdlib.h>
#include <string.h>
int main(void){ void *p=0; if(posix_memalign(&p,4096,4096)) return 2; memset(p,1,4096); unsigned long c; asm volatile("mrs %0, ctr_el0":"=r"(c)); printf("CTR line %lu\n",4ul<<((c>>16)&15)); fflush(stdout); asm volatile("dc civac, %0"::"r"(p):"memory"); asm volatile("dsb sy":::"memory"); puts("dc civac supported"); free(p); }
