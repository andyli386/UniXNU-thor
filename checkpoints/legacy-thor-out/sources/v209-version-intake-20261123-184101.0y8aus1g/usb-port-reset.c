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
        unsigned char endpoint_status[2];
        int healthy=1;
        const int ep[2]={1,129};
        for(int k=0;k<2;k++) {
            rc=libusb_control_transfer(h, 0x82, LIBUSB_REQUEST_GET_STATUS, 0, ep[k],endpoint_status,2,1000);
            printf("endpoint %02x GET_STATUS %d halt=%d\n",ep[k],rc,rc==2?(endpoint_status[0]&1):-1);
            if(rc!=2) healthy=0;
        }
        if(healthy) {
            rc=libusb_reset_device(h);
            printf("USB-only reset result %d %s\n",rc,libusb_error_name(rc));result=rc?1:0;
        }
        libusb_close(h);
    }
    libusb_free_device_list(list,1);libusb_exit(ctx);
    return result;
}
