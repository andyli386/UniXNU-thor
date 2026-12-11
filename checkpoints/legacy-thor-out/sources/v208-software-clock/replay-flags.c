#include <assert.h>
#include <stdint.h>
#include <stdio.h>
static uint32_t server_mask(uint32_t incoming) {
    register uint32_t flags __asm("w8") = incoming;
    __asm__ volatile(".inst 0x12157908" : "+r"(flags));
    return flags;
}
int main(void) {
    const uint32_t high[] = {0, 0xffffffff, 0xa5a50000, 0x5a5a0000};
    unsigned iterations=0;
    for(unsigned k=0;k<sizeof(high)/sizeof(*high);++k) {
        for(uint32_t low=0;low<=0xffff;++low) {
            uint32_t f=(high[k]&0xffff0000U)|low, out=server_mask(f);
            assert(out==(f&~0x400U));
            assert(((out>>8)&4)==0);
            if (!(f&0x400U)) assert(out==f);
            ++iterations;
        }
    }
    printf("PASS %u native arm64 decoded LayerHost flag patterns\n",iterations);
}
