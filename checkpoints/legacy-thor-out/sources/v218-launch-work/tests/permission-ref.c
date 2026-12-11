#include <stdint.h>
/* Stage-1, non-global access flag, SH=inner/outer, AttrIdx=WB/NC. */
uint64_t source_permission_pte(unsigned prot,unsigned cached)
{
    uint64_t bits = (1u<<11) | (1u<<10) | ((cached?3u:2u)<<8) | (cached?4u:0u);
    if(!(prot&2))bits|=1u<<7;
    if(!(prot&8))bits|=1u<<6;
    if(!(prot&4))bits|=UINT64_C(3)<<53;
    return bits;
}
