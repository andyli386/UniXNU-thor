#!/usr/bin/env python3

"""Run host tests against the staged implementation rather than a duplicate."""

import subprocess
import sys
from pathlib import Path

stage = Path(sys.argv[1]).resolve()
source = (stage / "DarwinBoot.c").read_text()
parser = source.split("STATIC UINTN mAudioDmaOffset", 1)[1].split("\nSTATIC\nBOOLEAN\nValidTrustCaches", 1)[0]
leases = source.split("STATIC\nVOID\nReleaseModemDma", 1)[1].split("\nSTATIC\nEFI_STATUS\nEFIAPI\nBoot", 1)[0]
harness = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint8_t UINT8;
typedef uint32_t UINT32;
typedef uint64_t UINT64;
typedef size_t UINTN;
typedef char CHAR8;
typedef uint64_t EFI_PHYSICAL_ADDRESS;
typedef uint64_t EFI_STATUS;
typedef int BOOLEAN;
typedef void VOID;
#define CONST const
#define STATIC static
#define FALSE 0
#define TRUE 1
#define MAX_UINTN SIZE_MAX
#define MAX_UINT32 UINT32_MAX
#define EFI_PAGES_TO_SIZE(n) ((uint64_t)(n) << 12)
#define EFI_PAGE_MASK 4095
#define SIZE_64KB UINT64_C(65536)
#define ALIGN_VALUE(x, n) (((x) + ((n) - 1)) & -((size_t)(n)))
#define CompareMem memcmp
#define AsciiStrCmp strcmp
#define ScanMem8(p, n, v) memchr(p, v, n)
#define EFI_ERROR(x) ((x) != 0)
#define EfiReservedMemoryType 0
#define AllocateMaxAddress 1

static UINT32 U32(const VOID *ptr) {
    UINT32 result;
    memcpy(&result, ptr, sizeof result);
    return result;
}
static UINT64 U64(const VOID *ptr) {
    UINT64 result;
    memcpy(&result, ptr, sizeof result);
    return result;
}
static BOOLEAN DarwinWindowSizeValid(UINT64 size) { return size == 0x10000000; }

static EFI_STATUS status;
static EFI_PHYSICAL_ADDRESS result;
static unsigned released, requested;
static EFI_STATUS allocate(unsigned how, unsigned kind, UINTN pages, EFI_PHYSICAL_ADDRESS *out)
{
    assert(how == AllocateMaxAddress && kind == EfiReservedMemoryType);
    assert(*out == UINT32_MAX);
    requested = (unsigned)pages;
    *out = result;
    return status;
}
static EFI_STATUS release(EFI_PHYSICAL_ADDRESS address, UINTN pages) {
    assert(address == result && pages == requested);
    released++;
    return 0;
}
static const struct {
    EFI_STATUS (*AllocatePages)(unsigned, unsigned, UINTN, EFI_PHYSICAL_ADDRESS *);
    EFI_STATUS (*FreePages)(EFI_PHYSICAL_ADDRESS, UINTN);
} services = {allocate, release};
static const __typeof__(services) *gBS = &services;
'''
tests = r'''
struct fixture { UINT8 data[512]; UINTN used; };
static void add32(struct fixture *f, UINT32 i) {
    assert(f->used < sizeof f->data - 4);
    memcpy(f->data + f->used, &i, sizeof i);
    f->used += 4;
}
static void property(struct fixture *f, const char *key, const void *value, UINT32 bytes) {
    assert(strlen(key) < 32 && f->used + 36 + ALIGN_VALUE(bytes,4) < sizeof f->data);
    memcpy(f->data+f->used,key,strlen(key));
    f->used+=32;
    add32(f,bytes);
    memcpy(f->data+f->used,value,bytes);
    f->used+=ALIGN_VALUE(bytes,4);
}
static int verify(struct fixture *f) {
    UINTN off=0, ram=MAX_UINTN, trust=MAX_UINTN;
    UINT64 window=0;
    BOOLEAN keep=FALSE;
    mAudioDmaOffset=mModemMetadataOffset=mRmtfsDmaOffset=MAX_UINTN;
    mRamWireOffset=mRamAllowedOffset=MAX_UINTN;
    mRamAllowedCount=0;
    return AdtNode(f->data,f->used,&off,0,3,&ram,&trust,&window,&keep) && off==f->used;
}
static void reset(struct fixture *f, int chosen, UINT32 properties) {
    memset(f,0,sizeof(*f));
    add32(f,0);
    add32(f,1);
    add32(f,properties+1);
    add32(f,0);
    property(f,"name",chosen?"chosen":"device",7);
}
int main(void) {
    struct fixture f;
    const UINT64 zero[2]={0,0}, nonzero[2]={0x90000000,0x10000};
    reset(&f,1,0);
    assert(verify(&f) && mModemMetadataOffset==MAX_UINTN);
    reset(&f,1,2);
    property(&f,"pong-modem-metadata",zero,16);
    property(&f,"pong-rmtfs-dma",zero,16);
    assert(verify(&f) && mModemMetadataOffset!=MAX_UINTN && mRmtfsDmaOffset!=MAX_UINTN);
    reset(&f,0,2);
    property(&f,"pong-modem-metadata",zero,16);
    property(&f,"pong-rmtfs-dma",zero,16);
    assert(!verify(&f));
    reset(&f,1,2);
    property(&f,"pong-modem-metadata",nonzero,16);
    property(&f,"pong-rmtfs-dma",zero,16);
    assert(!verify(&f));
    reset(&f,1,2);
    property(&f,"pong-modem-metadata",zero,16);
    property(&f,"pong-rmtfs-dma",zero,8);
    assert(!verify(&f));
    reset(&f,1,1);
    property(&f,"pong-modem-metadata",zero,16);
    assert(!verify(&f));
    reset(&f,1,3);
    property(&f,"pong-modem-metadata",zero,16);
    property(&f,"pong-rmtfs-dma",zero,16);
    property(&f,"pong-rmtfs-dma",zero,16);
    assert(!verify(&f));

    status=1; result=UINT64_C(0xfee00000);
    assert(ReserveModemDma(RMTFS_DMA_PAGES)==0 && requested==640 && released==0);
    status=0;
    assert(ReserveModemDma(RMTFS_DMA_PAGES)==result && released==0);
    result=0xffff0000;
    assert(ReserveModemDma(MODEM_METADATA_PAGES)==result && requested==16 && released==0);
    result=0xffff1000;
    assert(ReserveModemDma(MODEM_METADATA_PAGES)==0 && released==1);
    result=0xff100123;
    assert(ReserveModemDma(MODEM_METADATA_PAGES)==0 && released==2);
    result=0;
    assert(ReserveModemDma(MODEM_METADATA_PAGES)==0 && released==3);
    result=0xff000000;
    EFI_PHYSICAL_ADDRESS reserved=result;
    ReleaseModemDma(&reserved,MODEM_METADATA_PAGES);
    assert(reserved==0 && released==4);
    ReleaseModemDma(&reserved,MODEM_METADATA_PAGES);
    assert(released==4);

    PONG_RAM_BANK banks[]={{0x90000000,0x10000000},{0xb0000000,0x10000000}};
    assert(ModemDmaDisjoint(0xfee00000,0xff000000,0xfd000000,banks,2));
    assert(!ModemDmaDisjoint(UINT64_C(0xfee00000),0,0xfd000000,banks,2));
    assert(!ModemDmaDisjoint(0xff010000,0xff000000,0xfd000000,banks,2));
    assert(!ModemDmaDisjoint(0xfee00000,0xff000000,0xfee00000,banks,2));
    assert(!ModemDmaDisjoint(0xfee00000,0xff000000,0xff020000,banks,2));
    assert(!ModemDmaDisjoint(0x90001000,0xff000000,0xfd000000,banks,2));
    assert(!ModemDmaDisjoint(0xfee00000,0xb0000000,0xfd000000,banks,2));
    assert(ModemDmaDisjoint(0xa0000000,0xff000000,0xfd000000,banks,2));
    assert(!DmaOverlap(UINT64_MAX-4095,4096,0,4096));
    puts("DarwinBoot placeholder, allocation, cleanup and disjointness tests passed");
    return 0;
}
'''
fixture = stage / "test-dma-source.c"
fixture.write_text(harness + "STATIC UINTN mAudioDmaOffset" + parser
                   + "STATIC\nVOID\nReleaseModemDma" + leases + tests)
binary = stage / "test-dma-source"
subprocess.run(["clang", "-O1", "-g", "-std=gnu11", "-fsanitize=address,undefined",
                "-fno-omit-frame-pointer", "-Wall", "-Wextra", "-Werror",
                str(fixture), "-o", str(binary)], check=True)
subprocess.run([str(binary)], check=True)
