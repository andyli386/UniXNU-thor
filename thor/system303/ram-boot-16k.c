/* Thor v303 single-image Fastboot RAM test, for hosts with unreliable large USB writes. */
#include <libusb.h>
#include <CommonCrypto/CommonDigest.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/stat.h>

#ifdef THOR_RECOVERY_RAM
enum { ImageBytes = 126865408, Block = 16384 };
static const char imagePath[] = "work/flash-kit-v282/thor-twrp-ram-only-candidate.img";
static const char digest[] = "6dc604e4ce75fdae3ab89c6b9c453d51d7253dbdc237c0c41adb4cd06179ccd0";
#else
enum { ImageBytes = 96432128, Block = 16384 };
#ifndef THOR_RAM_IMAGE
#define THOR_RAM_IMAGE "images/v303-system/boot-thor-unixnu-v303-system.img"
#endif
static const char imagePath[] = THOR_RAM_IMAGE;
#ifndef THOR_RAM_SHA256
#define THOR_RAM_SHA256 "e12c87ebcf1b9d5d7ad6fad9a6443d570423d71b15d7187f65e1a48fb01e9674"
#endif
static const char digest[] = THOR_RAM_SHA256;
#endif
struct link { libusb_device_handle *handle; int iface; uint8_t in, out; };
static bool endpoints(libusb_device *device, struct link *target) {
    struct libusb_config_descriptor *config = NULL;
    if (libusb_get_active_config_descriptor(device,&config)) return false;
    bool found = false;
    for (int i=0;i<config->bNumInterfaces && !found;i++) {
        const struct libusb_interface *iface=&config->interface[i];
        for (int j=0;j<iface->num_altsetting && !found;j++) {
            const struct libusb_interface_descriptor *d=&iface->altsetting[j];
            if (d->bInterfaceClass != 0xff || d->bInterfaceSubClass != 0x42 || d->bInterfaceProtocol != 3 || d->bAlternateSetting != 0) continue;
            uint8_t in=0,out=0;
            for (int k=0;k<d->bNumEndpoints;k++) {
                const struct libusb_endpoint_descriptor *p=&d->endpoint[k];
                if ((p->bmAttributes & LIBUSB_TRANSFER_TYPE_MASK) != LIBUSB_TRANSFER_TYPE_BULK) continue;
                if (p->bEndpointAddress & LIBUSB_ENDPOINT_IN) in=p->bEndpointAddress; else out=p->bEndpointAddress;
            }
            if (in && out) { target->iface=d->bInterfaceNumber;target->in=in;target->out=out;found=true; }
        }
    }
    libusb_free_config_descriptor(config);
    return found;
}
static bool open_thor(struct link *target) {
    const char *expected=getenv("THOR_SERIAL");
    if (!expected || !*expected || strlen(expected)>=128) return false;
    libusb_device **list=NULL;
    ssize_t count=libusb_get_device_list(NULL,&list);
    if (count<0) return false;
    unsigned matches=0;
    for (ssize_t i=0;i<count;i++) {
        struct libusb_device_descriptor desc;
        struct link candidate={0};
        if (libusb_get_device_descriptor(list[i],&desc) || desc.idVendor!=0x18d1 || desc.idProduct!=0xd00d || !endpoints(list[i],&candidate)) continue;
        if (libusb_open(list[i],&candidate.handle)) continue;
        unsigned char serial[128];
        int len=libusb_get_string_descriptor_ascii(candidate.handle,desc.iSerialNumber,serial,sizeof(serial));
        if (len>0 && (size_t)len==strlen(expected) && !memcmp(serial,expected,(size_t)len)) {
            if (++matches==1) { *target=candidate;continue; }
        }
        libusb_close(candidate.handle);
    }
    libusb_free_device_list(list,1);
    return matches == 1 && libusb_claim_interface(target->handle,target->iface)==0;
}
static bool send_bytes(struct link *l,const unsigned char *data,int size) {
    int actual=0;
    int rc=libusb_bulk_transfer(l->handle,l->out,(unsigned char *)data,size,&actual,3500);
    if (rc || actual!=size) { fprintf(stderr,"USB OUT %s %d/%d\n",libusb_error_name(rc),actual,size);return false; }
    return true;
}
static bool status(struct link *l,const char *expected) {
    for (int i=0;i<32;i++) {
        unsigned char buf[256]={0};int actual=0;
        int rc=libusb_bulk_transfer(l->handle,l->in,buf,sizeof(buf)-1,&actual,5000);
        if (!rc && actual==0) continue;
        if (rc || actual < 4) { fprintf(stderr,"USB IN %s %d bytes\n",libusb_error_name(rc),actual);return false; }
        int wire=actual;
        while (actual && buf[actual-1]==0) actual--;
        if (actual<4) return false;
        if (!memcmp(buf,"INFO",4) || !memcmp(buf,"TEXT",4)) continue;
        if ((int)strlen(expected)==actual && !memcmp(buf,expected,actual)) {
            if (wire!=actual) fprintf(stderr,"Fastboot %.4s response: %d content bytes, %d trailing zero bytes\n",buf,actual,wire-actual);
            return true;
        }
        fprintf(stderr,"unexpected fastboot response (%d bytes):",wire);
        for (int j=0;j<wire && j<80;j++) fprintf(stderr," %02x",buf[j]);
        fputc('\n',stderr);return false;
    }
    return false;
}
static bool command(struct link *l,const char *name,const char *expected) {
    return send_bytes(l,(const unsigned char *)name,(int)strlen(name)) && status(l,expected);
}
static bool verified(const unsigned char *img) {
    unsigned char out[CC_SHA256_DIGEST_LENGTH];char hex[65];
    CC_SHA256(img,ImageBytes,out);
    for (int i=0;i<CC_SHA256_DIGEST_LENGTH;i++) snprintf(hex+2*i,3,"%02x",out[i]);
    return !strcmp(hex,digest);
}
static int transfer_image(struct link *l,const unsigned char *img,bool pending) {
    for (int pos=0;pos<ImageBytes;) {
        int length=ImageBytes-pos<Block?ImageBytes-pos:Block;
        if (!send_bytes(l,img+pos,length)) { fprintf(stderr,"image transfer interrupted at byte %d\n",pos);return 4; }
        pos+=length;
        if (pending && pos==Block) {
            unsigned char early[256]; int n=0;
            int rc=libusb_bulk_transfer(l->handle,l->in,early,sizeof early,&n,100);
            if (rc!=LIBUSB_ERROR_TIMEOUT || n) {
                fprintf(stderr,"pending DATA transfer not confirmed after Android header block: %s %d bytes\n",libusb_error_name(rc),n);
                return 4;
            }
        }
        if (pos%(8*1024*1024)==0) { printf("Sent %d MiB\n",pos/(1024*1024));fflush(stdout); }
    }
    if (!status(l,"OKAY")) return 5;
    puts("Sending verified boot.img OKAY");
    puts("Requesting boot from RAM"); fflush(stdout);
    if (!command(l,"boot","OKAY")) return 6;
    puts("Booting OKAY");return 0;
}
static int run(struct link *l, bool probe, const unsigned char *img) {
    if (!command(l,"getvar:product","OKAYthor") || !command(l,"getvar:current-slot","OKAYa") || !command(l,"getvar:is-userspace","OKAYno")) return 2;
    puts("product thor, active slot a, bootloader fastboot confirmed");
    if (probe) return 0;
    char request[32],reply[20];
    snprintf(request,sizeof request,"download:%08x",ImageBytes);
    snprintf(reply,sizeof reply,"DATA%08x",ImageBytes);
    if (!command(l,request,reply)) return 3;
    return transfer_image(l,img,false);
}

int main(int argc, char **argv) {
    if (argc!=2 || (strcmp(argv[1],"--probe") && strcmp(argv[1],"--boot") && strcmp(argv[1],"--verify-image"))) return 64;
    bool probe=!strcmp(argv[1],"--probe");
    unsigned char *img=NULL;
    if (!probe) {
        FILE *f=fopen(imagePath,"rb"); img=malloc(ImageBytes);
        if (!f || !img || fread(img,1,ImageBytes,f)!=ImageBytes || fgetc(f)!=EOF || ferror(f) || !verified(img)) { fputs("release digest/size mismatch\n",stderr);return 65; }
        fclose(f);
        if (!strcmp(argv[1],"--verify-image")) { free(img);puts("release image digest OK");return 0; }
    }
    if (libusb_init(NULL)) return 1;
    struct link l={0}; int rc=1;
    if (open_thor(&l)) {
        rc=run(&l,probe,img);
        libusb_release_interface(l.handle,l.iface);
    } else fputs("target fastboot interface unavailable\n",stderr);
    if (l.handle) libusb_close(l.handle);
    libusb_exit(NULL);free(img);return rc;
}
