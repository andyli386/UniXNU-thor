#include <assert.h>
#define libusb_bulk_transfer test_bulk
#define main tool_main
#include "ram-boot-16k.c"
#undef main
#undef libusb_bulk_transfer
enum failcase { PASS, OUTFAIL, NACK, WRONGPRODUCT, WRONGSIZE, NODATAACK, PADDED, BADPAD };
static enum failcase scenario;static int phase, sent, boots;
static unsigned char *base;
int test_bulk(libusb_device_handle *h, unsigned char ep, unsigned char *data, int len, int *actual, unsigned t) {
    (void)h;(void)t; *actual=len;
    static const char *cmds[]={"getvar:product","getvar:current-slot","getvar:is-userspace","download:05bf7000"};
    if(ep==1) {
        if(phase==8) {
            assert(len<=Block && sent+len<=ImageBytes && data==base+sent);
            if (scenario==OUTFAIL && sent>2*Block) { *actual=0; return LIBUSB_ERROR_IO; }
            sent+=len; if(sent==ImageBytes) phase++;
        } else if(phase==10) {
            assert(len==4 && !memcmp(data,"boot",4));boots++;phase++;
        } else {
            char buf[32];snprintf(buf,sizeof buf,"download:%08x",ImageBytes);
            const char *cmd=phase==6?buf:cmds[phase/2];
            assert(phase%2==0 && len==(int)strlen(cmd) && !memcmp(data,cmd,len));phase++;
        }
        return 0;
    }
    assert(ep==0x81);
    char size[16];snprintf(size,sizeof size,"DATA%08x",scenario==WRONGSIZE?0:ImageBytes);
    const char *reply=phase==1?(scenario==WRONGPRODUCT?"OKAYelse":"OKAYthor"):phase==3?"OKAYa":phase==5?"OKAYno":phase==7?(scenario==NACK?"FAILunavailable":size):phase==9 && scenario==NODATAACK?"FAILbad":"OKAY";
    assert(phase%2==1 && len>=(int)strlen(reply));*actual=(int)strlen(reply);memcpy(data,reply,*actual);
    if ((scenario==PADDED || scenario==BADPAD) && (phase==7 || phase==9 || phase==11)) {
        memset(data+*actual,0,64-*actual); if(scenario==BADPAD) data[63]=0x5a;
        *actual=64;
    }
    phase++;return 0;
}
int main(void) {
    struct link l={.in=0x81,.out=1};
    base=calloc(1,ImageBytes);assert(base);
    for(int c=PASS;c<=BADPAD;c++) {
        scenario=c;phase=0;sent=0;boots=0;
        assert((run(&l,false,base)==0)==(scenario==PASS || scenario==PADDED));
        assert(boots==(scenario==PASS || scenario==PADDED));
    }
    free(base);puts("eight RAM transport cases passed; failures never issued boot");
}
