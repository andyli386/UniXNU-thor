#include <libusb.h>
#include <string.h>
#include <stdio.h>
int main(void) {
    libusb_context *ctx=NULL;
    libusb_device_handle *h=NULL;
    libusb_device **list=NULL;
    if (libusb_init(&ctx)) return 1;
    ssize_t n=libusb_get_device_list(ctx,&list);
    for(ssize_t i=0;i<n;i++) {
        struct libusb_device_descriptor d;
        if(libusb_get_device_descriptor(list[i],&d)||d.idVendor!=0x18d1||d.idProduct!=0xd00d) continue;
        if(libusb_open(list[i],&h)) continue;
        unsigned char s[96]={0};
        if(libusb_get_string_descriptor_ascii(h,d.iSerialNumber,s,sizeof(s))==8 && !strcmp((char*)s,"THOR_SERIAL_NOT_SET")) break;
        libusb_close(h); h=NULL;
    }
    if(!h){puts("target absent");return 2;}
    int rc=libusb_reset_device(h);
    printf("scoped USB reset rc=%s\n", libusb_error_name(rc));
    libusb_close(h);libusb_free_device_list(list,1);libusb_exit(ctx);
    return rc!=0;
}
