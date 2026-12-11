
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
STATIC UINTN mAudioDmaOffset = MAX_UINTN;
#define MODEM_METADATA_PAGES  16
#define RMTFS_DMA_PAGES       640
STATIC UINTN mModemMetadataOffset = MAX_UINTN, mRmtfsDmaOffset = MAX_UINTN;
#define PONG_RAM_MAX 64
#define PONG_RAM_WIRE_SIZE (32 + PONG_RAM_MAX * 16)
STATIC UINTN mRamWireOffset = MAX_UINTN, mRamAllowedOffset = MAX_UINTN, mRamAllowedCount;
typedef struct { UINT64 Start, Size; } PONG_RAM_BANK;

STATIC
BOOLEAN
AdtNode (CONST UINT8 *Data, UINTN Size, UINTN *Offset, UINTN Depth, UINTN ParentPath, UINTN *RamdiskOffset, UINTN *TrustCacheOffset, UINT64 *WindowSize, BOOLEAN *KeepPacked)
{
  UINT32 Properties;
  UINT32 Children;
  UINT32 Length;
  UINTN  Index;
  UINTN  Path;
  UINTN  Candidate;
  UINTN  TrustCandidate;
  UINTN  MemoryCandidate;
  UINTN  AudioCandidate, RamCandidate, AllowedCandidate, AllowedCount;
  UINTN  ModemMetadataCandidate, RmtfsDmaCandidate;
  CONST UINT8 *Name;
  UINTN  NameLength;

  Name = NULL;
  NameLength = 0;
  Candidate = MAX_UINTN;
  TrustCandidate = MAX_UINTN;
  MemoryCandidate = MAX_UINTN;
  AudioCandidate = MAX_UINTN;
  ModemMetadataCandidate = RmtfsDmaCandidate = MAX_UINTN;
  RamCandidate = AllowedCandidate = MAX_UINTN; AllowedCount = 0;
  if ((Depth > 64) || (Size - *Offset < 8)) { return FALSE; }
  Properties = U32 (Data + *Offset);
  Children = U32 (Data + *Offset + 4);
  *Offset += 8;
  if (Properties > (Size - *Offset) / 36) { return FALSE; }
  for (Index = 0; Index < Properties; Index++) {
    if (Size - *Offset < 36) { return FALSE; }
    if (ScanMem8 (Data + *Offset, 32, 0) == NULL) { return FALSE; }
    Length = U32 (Data + *Offset + 32);
    *Offset += 36;
    if (Length > Size - *Offset) { return FALSE; }
    if (AsciiStrCmp ((CONST CHAR8 *)(Data + *Offset - 36), "name") == 0) {
      if (Name != NULL) { return FALSE; }
      Name = Data + *Offset;
      NameLength = Length;
    }
    if ((AsciiStrCmp ((CONST CHAR8 *)(Data + *Offset - 36), "RAMDisk") == 0) ||
        (AsciiStrCmp ((CONST CHAR8 *)(Data + *Offset - 36), "PackedRAMDisk") == 0)) {
      if (AsciiStrCmp ((CONST CHAR8 *)(Data + *Offset - 36), "PackedRAMDisk") == 0) {
        if (*KeepPacked) { return FALSE; }
        *KeepPacked = TRUE;
      }
      if ((Candidate != MAX_UINTN) || (Length != 16)) { return FALSE; }
      Candidate = *Offset;
    }
    if (AsciiStrCmp ((CONST CHAR8 *)(Data + *Offset - 36), "darwinboot-memory-ranges") == 0) {
      if ((mRamWireOffset != MAX_UINTN) || (RamCandidate != MAX_UINTN) || (Length != PONG_RAM_WIRE_SIZE)) { return FALSE; }
      RamCandidate = *Offset;
    }
    if (AsciiStrCmp ((CONST CHAR8 *)(Data + *Offset - 36), "pong-allocatable-ram") == 0) {
      if ((mRamAllowedOffset != MAX_UINTN) || (AllowedCandidate != MAX_UINTN) || !Length || Length % 16 || Length / 16 > PONG_RAM_MAX) { return FALSE; }
      AllowedCandidate = *Offset;
      AllowedCount = Length / 16;
    }
    if (AsciiStrCmp ((CONST CHAR8 *)(Data + *Offset - 36), "pong-audio-dma") == 0) {
      if ((AudioCandidate != MAX_UINTN) || (Length != 16)) { return FALSE; }
      AudioCandidate = *Offset;
    }
    UINTN *DmaCandidate = NULL;
    if (AsciiStrCmp ((CONST CHAR8 *)(Data + *Offset - 36), "pong-modem-metadata") == 0) {
      DmaCandidate = &ModemMetadataCandidate;
    } else if (AsciiStrCmp ((CONST CHAR8 *)(Data + *Offset - 36), "pong-rmtfs-dma") == 0) {
      DmaCandidate = &RmtfsDmaCandidate;
    }
    if (DmaCandidate != NULL) {
      if ((*DmaCandidate != MAX_UINTN) || (Length != 16) ||
          (U64 (Data + *Offset) != 0) || (U64 (Data + *Offset + 8) != 0)) { return FALSE; }
      *DmaCandidate = *Offset;
    }
    if (AsciiStrCmp ((CONST CHAR8 *)(Data + *Offset - 36), "TrustCache") == 0) {
      if ((TrustCandidate != MAX_UINTN) || (Length != 16)) { return FALSE; }
      TrustCandidate = *Offset;
    }
    if (AsciiStrCmp ((CONST CHAR8 *)(Data + *Offset - 36), "darwinboot-memory-size") == 0) {
      if ((MemoryCandidate != MAX_UINTN) || (Length != 8)) { return FALSE; }
      MemoryCandidate = *Offset;
    }
    *Offset += Length;
    if (ALIGN_VALUE (*Offset, 4) > Size) { return FALSE; }
    *Offset = ALIGN_VALUE (*Offset, 4);
  }
  Path = 3;
  if (Depth == 0) { Path = 0; }
  if ((Depth == 1) && (ParentPath == 0) && (NameLength == 7) && (CompareMem (Name, "chosen", 7) == 0)) { Path = 1; }
  if ((Depth == 2) && (ParentPath == 1) && (NameLength == 11) && (CompareMem (Name, "memory-map", 11) == 0)) { Path = 2; }
  if ((Path == 2) && (Candidate != MAX_UINTN)) {
    if (*RamdiskOffset != MAX_UINTN) { return FALSE; }
    *RamdiskOffset = Candidate;
  }
  if ((Path == 2) && (TrustCandidate != MAX_UINTN)) {
    if (*TrustCacheOffset != MAX_UINTN) { return FALSE; }
    *TrustCacheOffset = TrustCandidate;
  }
  if (AudioCandidate != MAX_UINTN) {
    if ((Path != 1) || (mAudioDmaOffset != MAX_UINTN)) { return FALSE; }
    mAudioDmaOffset = AudioCandidate;
  }
  if (ModemMetadataCandidate != MAX_UINTN || RmtfsDmaCandidate != MAX_UINTN) {
    if ((Path != 1) || (ModemMetadataCandidate == MAX_UINTN) || (RmtfsDmaCandidate == MAX_UINTN) ||
        (mModemMetadataOffset != MAX_UINTN) || (mRmtfsDmaOffset != MAX_UINTN)) { return FALSE; }
    mModemMetadataOffset = ModemMetadataCandidate;
    mRmtfsDmaOffset = RmtfsDmaCandidate;
  }
  if (RamCandidate != MAX_UINTN || AllowedCandidate != MAX_UINTN) {
    if (Path != 1 || RamCandidate == MAX_UINTN || AllowedCandidate == MAX_UINTN) { return FALSE; }
    mRamWireOffset = RamCandidate; mRamAllowedOffset = AllowedCandidate; mRamAllowedCount = AllowedCount;
  }
  if (MemoryCandidate != MAX_UINTN) {
    if ((Path != 1) || (*WindowSize != 0)) { return FALSE; }
    *WindowSize = U64 (Data + MemoryCandidate);
    if (!DarwinWindowSizeValid (*WindowSize)) { return FALSE; }
  }
  if (Children > (Size - *Offset) / 8) { return FALSE; }
  for (Index = 0; Index < Children; Index++) {
    if (!AdtNode (Data, Size, Offset, Depth + 1, Path, RamdiskOffset, TrustCacheOffset, WindowSize, KeepPacked)) { return FALSE; }
  }
  return TRUE;
}
STATIC
VOID
ReleaseModemDma (EFI_PHYSICAL_ADDRESS *Address, UINTN Pages)
{
  if (*Address != 0) {
    gBS->FreePages (*Address, Pages);
    *Address = 0;
  }
}

STATIC
EFI_PHYSICAL_ADDRESS
ReserveModemDma (UINTN Pages)
{
  EFI_PHYSICAL_ADDRESS Address = MAX_UINT32;
  UINT64 Bytes = EFI_PAGES_TO_SIZE (Pages);
  EFI_STATUS Status;

  Status = gBS->AllocatePages (AllocateMaxAddress, EfiReservedMemoryType, Pages, &Address);
  if (EFI_ERROR (Status)) { return 0; }
  if ((Address == 0) || ((Address & EFI_PAGE_MASK) != 0) ||
      (Address > ((UINT64)MAX_UINT32 + 1) - Bytes)) {
    gBS->FreePages (Address, Pages);
    return 0;
  }
  return Address;
}

STATIC
BOOLEAN
DmaOverlap (UINT64 Start, UINT64 Size, UINT64 Other, UINT64 OtherSize)
{
  // Compare distances to avoid end-address overflow.
  return (Start >= Other) ? (Start - Other < OtherSize) : (Other - Start < Size);
}

STATIC
BOOLEAN
ModemDmaDisjoint (
  EFI_PHYSICAL_ADDRESS Metadata,
  EFI_PHYSICAL_ADDRESS Rmtfs,
  EFI_PHYSICAL_ADDRESS Audio,
  CONST PONG_RAM_BANK  *Owned,
  UINTN                OwnedCount
  )
{
  UINT64 MetadataBytes = EFI_PAGES_TO_SIZE (MODEM_METADATA_PAGES);
  UINT64 RmtfsBytes = EFI_PAGES_TO_SIZE (RMTFS_DMA_PAGES);
  UINTN  Index;

  if ((Metadata == 0) || (Rmtfs == 0) ||
      DmaOverlap (Metadata, MetadataBytes, Rmtfs, RmtfsBytes) ||
      ((Audio != 0) &&
       (DmaOverlap (Metadata, MetadataBytes, Audio, SIZE_64KB) ||
        DmaOverlap (Rmtfs, RmtfsBytes, Audio, SIZE_64KB)))) { return FALSE; }
  for (Index = 0; Index < OwnedCount; Index++) {
    if (DmaOverlap (Metadata, MetadataBytes, Owned[Index].Start, Owned[Index].Size) ||
        DmaOverlap (Rmtfs, RmtfsBytes, Owned[Index].Start, Owned[Index].Size)) { return FALSE; }
  }
  return TRUE;
}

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
