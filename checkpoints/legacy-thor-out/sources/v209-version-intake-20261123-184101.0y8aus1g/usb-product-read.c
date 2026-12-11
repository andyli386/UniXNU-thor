#include <libusb.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    libusb_context *ctx = NULL;
    libusb_device **list = NULL;
    int rc = libusb_init(&ctx);
    if (rc != 0) return 1;
    ssize_t count = libusb_get_device_list(ctx, &list);
    int result = 1;
    for (ssize_t i=0; i<count; ++i) {
        struct libusb_device_descriptor desc;
        if (libusb_get_device_descriptor(list[i], &desc) || desc.idVendor != 0x18d1 || desc.idProduct != 0xd00d) continue;
        libusb_device_handle *h = NULL;
        rc=libusb_open(list[i],&h);
        if(rc) {printf("open %s\n",libusb_error_name(rc));continue;}
        unsigned char serial[128] = {0};
        rc=libusb_get_string_descriptor_ascii(h, desc.iSerialNumber, serial, sizeof serial-1);
        if(rc<=0 || strcmp((char*)serial,"THOR_SERIAL_NOT_SET")) {printf("serial read %d\n",rc);libusb_close(h);continue;}
        struct libusb_config_descriptor *cfg=NULL;
        if(libusb_get_active_config_descriptor(list[i],&cfg)) {libusb_close(h);continue;}
        for(int j=0;j<cfg->bNumInterfaces;j++) {
            const struct libusb_interface_descriptor *iface=&cfg->interface[j].altsetting[0];
            if(iface->bInterfaceClass!=255 || iface->bInterfaceSubClass!=0x42 || iface->bInterfaceProtocol!=3) continue;
            unsigned char in=0,out=0;
            for(int k=0;k<iface->bNumEndpoints;++k) {
                const struct libusb_endpoint_descriptor *ep=&iface->endpoint[k];
                if((ep->bmAttributes & LIBUSB_TRANSFER_TYPE_MASK)!=LIBUSB_TRANSFER_TYPE_BULK) continue;
                if(ep->bEndpointAddress & LIBUSB_ENDPOINT_IN) in=ep->bEndpointAddress; else out=ep->bEndpointAddress;
            }
            if(!in || !out) continue;
            rc=libusb_claim_interface(h,iface->bInterfaceNumber);
            printf("interface %d in=%02x out=%02x claim=%s\n",iface->bInterfaceNumber,in,out,libusb_error_name(rc));
            if(rc) continue;
            unsigned char cmd[]="getvar:product", reply[65]={0};
            int n=0;
            rc=libusb_bulk_transfer(h,out,cmd,sizeof(cmd)-1,&n,2000);
            printf("getvar write %s bytes=%d\n",libusb_error_name(rc),n);
            if(rc==0 && n==sizeof(cmd)-1) {
                rc=libusb_bulk_transfer(h,in,reply,sizeof(reply)-1,&n,3000);
                printf("getvar read %s bytes=%d reply=%.*s\n",libusb_error_name(rc),n,n,reply);
                if(rc==0 && n==8 && !memcmp(reply,"OKAYthor",8)) result=0;
            }
            libusb_release_interface(h,iface->bInterfaceNumber);
        }
        libusb_free_config_descriptor(cfg);libusb_close(h);
    }
    libusb_free_device_list(list,1);libusb_exit(ctx);
    return result;
}
