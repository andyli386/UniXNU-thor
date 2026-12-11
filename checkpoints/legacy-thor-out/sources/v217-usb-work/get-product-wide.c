#include <libusb.h>
#include <stdio.h>
#include <string.h>
int main(void) {
    libusb_context *ctx = NULL;
    if (libusb_init(&ctx) != 0) return 1;
    libusb_device_handle *h = libusb_open_device_with_vid_pid(ctx, 0x18d1, 0xd00d);
    if (!h) { puts("device absent"); return 2; }
    libusb_device *dev = libusb_get_device(h);
    struct libusb_device_descriptor d;
    struct libusb_config_descriptor *config = NULL;
    unsigned char serial[64] = {0}, in = 0, out = 0;
    int iface = -1, rc = libusb_get_device_descriptor(dev, &d);
    if (rc != 0 || libusb_get_string_descriptor_ascii(h,d.iSerialNumber,serial,sizeof serial) != 8 || strcmp((char *)serial,"THOR_SERIAL_NOT_SET")) return 3;
    if (libusb_get_active_config_descriptor(dev, &config) != 0) return 4;
    for (int i=0; i<config->bNumInterfaces; i++) {
        const struct libusb_interface_descriptor *alt = config->interface[i].altsetting;
        if (alt->bInterfaceClass != 255 || alt->bInterfaceSubClass != 66 || alt->bInterfaceProtocol != 3) continue;
        iface = alt->bInterfaceNumber;
        for(int j=0; j<alt->bNumEndpoints; j++){
            const struct libusb_endpoint_descriptor *ep=alt->endpoint+j;
            if ((ep->bmAttributes & 3) != LIBUSB_TRANSFER_TYPE_BULK) continue;
            if (ep->bEndpointAddress & 128) in=ep->bEndpointAddress; else out=ep->bEndpointAddress;
        }
        break;
    }
    libusb_free_config_descriptor(config);
    if (iface < 0 || !in || !out) return 5;
    rc=libusb_claim_interface(h,iface);
    printf("serial=%s iface=%d endpoints=%02x/%02x claim=%s\n",serial,iface,out,in,libusb_error_name(rc));
    if (rc!=0) return 6;
    int n=0;
    unsigned char cmd[]="getvar:product",reply[4097]={0};
    rc=libusb_bulk_transfer(h,out,cmd,sizeof(cmd)-1,&n,1800);
    printf("query=%s bytes=%d\n",libusb_error_name(rc),n);
    if (rc==0 && n==sizeof(cmd)-1) {
        rc=libusb_bulk_transfer(h,in,reply,4096,&n,2500);
        printf("reply=%s bytes=%d data=%.*s\n",libusb_error_name(rc),n,n,reply);
    }
    libusb_release_interface(h,iface);libusb_close(h);libusb_exit(ctx);
    return rc==0 && n==8 && !memcmp(reply,"OKAYthor",8)?0:7;
}
