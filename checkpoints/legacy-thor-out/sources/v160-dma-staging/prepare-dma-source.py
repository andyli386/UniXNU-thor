#!/usr/bin/env python3

"""Stage the Thor DarwinBoot low-DMA reservation patch without editing its source tree."""

import argparse
import difflib
from pathlib import Path


def edit(source):
    def once(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError(f"incompatible DarwinBoot source at {old[:85]!r}")
        source = source.replace(old, new, 1)

    once(
        "STATIC UINTN mAudioDmaOffset = MAX_UINTN;\n",
        """STATIC UINTN mAudioDmaOffset = MAX_UINTN;
#define MODEM_METADATA_PAGES  16
#define RMTFS_DMA_PAGES       640
STATIC UINTN mModemMetadataOffset = MAX_UINTN, mRmtfsDmaOffset = MAX_UINTN;
""",
    )
    once(
        "  UINTN  AudioCandidate, RamCandidate, AllowedCandidate, AllowedCount;\n",
        """  UINTN  AudioCandidate, RamCandidate, AllowedCandidate, AllowedCount;
  UINTN  ModemMetadataCandidate, RmtfsDmaCandidate;
""",
    )
    once(
        "  AudioCandidate = MAX_UINTN;\n",
        """  AudioCandidate = MAX_UINTN;
  ModemMetadataCandidate = RmtfsDmaCandidate = MAX_UINTN;
""",
    )
    once(
        """    if (AsciiStrCmp ((CONST CHAR8 *)(Data + *Offset - 36), "TrustCache") == 0) {
""",
        """    UINTN *DmaCandidate = NULL;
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
""",
    )
    once(
        """  if (RamCandidate != MAX_UINTN || AllowedCandidate != MAX_UINTN) {
""",
        """  if (ModemMetadataCandidate != MAX_UINTN || RmtfsDmaCandidate != MAX_UINTN) {
    if ((Path != 1) || (ModemMetadataCandidate == MAX_UINTN) || (RmtfsDmaCandidate == MAX_UINTN) ||
        (mModemMetadataOffset != MAX_UINTN) || (mRmtfsDmaOffset != MAX_UINTN)) { return FALSE; }
    mModemMetadataOffset = ModemMetadataCandidate;
    mRmtfsDmaOffset = RmtfsDmaCandidate;
  }
  if (RamCandidate != MAX_UINTN || AllowedCandidate != MAX_UINTN) {
""",
    )
    marker = """STATIC
EFI_STATUS
EFIAPI
Boot (
"""
    once(marker, """STATIC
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

""" + marker)
    once(
        "  EFI_PHYSICAL_ADDRESS            AudioAddress = 0;\n",
        """  EFI_PHYSICAL_ADDRESS            AudioAddress = 0;
  EFI_PHYSICAL_ADDRESS            ModemMetadataAddress = 0;
  EFI_PHYSICAL_ADDRESS            RmtfsDmaAddress = 0;
""",
    )
    once(
        "  mAudioDmaOffset = MAX_UINTN;\n",
        """  mAudioDmaOffset = MAX_UINTN;
  mModemMetadataOffset = mRmtfsDmaOffset = MAX_UINTN;
""",
    )
    once(
        "  ArgsAddress = ALIGN_VALUE (Address + Kernel.End - Kernel.Base, SIZE_16KB);\n",
        """  if (mModemMetadataOffset != MAX_UINTN) {
    // Reserve the larger separately owned window first, before XNU claims
    // extra conventional RAM. Both leases are needed by the modem worker.
    RmtfsDmaAddress = ReserveModemDma (RMTFS_DMA_PAGES);
    if (RmtfsDmaAddress != 0) {
      ModemMetadataAddress = ReserveModemDma (MODEM_METADATA_PAGES);
    }
    if (ModemMetadataAddress == 0) {
      ReleaseModemDma (&RmtfsDmaAddress, RMTFS_DMA_PAGES);
    }
  }
  ArgsAddress = ALIGN_VALUE (Address + Kernel.End - Kernel.Base, SIZE_16KB);
""",
    )
    once(
        '  Stage = L"READY TO ENTER";\n',
        """  if (mModemMetadataOffset != MAX_UINTN) {
    if (OwnedCount == 0) {
      Owned[0] = (PONG_RAM_BANK){Address, WindowSize};
      OwnedCount = 1;
    }
    if (ModemDmaDisjoint (ModemMetadataAddress, RmtfsDmaAddress, AudioAddress, Owned, OwnedCount)) {
      ZeroMem ((VOID *)(UINTN)ModemMetadataAddress, EFI_PAGES_TO_SIZE (MODEM_METADATA_PAGES));
      FlushRange (ModemMetadataAddress, EFI_PAGES_TO_SIZE (MODEM_METADATA_PAGES));
      ZeroMem ((VOID *)(UINTN)RmtfsDmaAddress, EFI_PAGES_TO_SIZE (RMTFS_DMA_PAGES));
      FlushRange (RmtfsDmaAddress, EFI_PAGES_TO_SIZE (RMTFS_DMA_PAGES));
      WriteUnaligned64 ((UINT64 *)(UINTN)(TreeAddress + mModemMetadataOffset), ModemMetadataAddress);
      WriteUnaligned64 ((UINT64 *)(UINTN)(TreeAddress + mModemMetadataOffset + 8), EFI_PAGES_TO_SIZE (MODEM_METADATA_PAGES));
      WriteUnaligned64 ((UINT64 *)(UINTN)(TreeAddress + mRmtfsDmaOffset), RmtfsDmaAddress);
      WriteUnaligned64 ((UINT64 *)(UINTN)(TreeAddress + mRmtfsDmaOffset + 8), EFI_PAGES_TO_SIZE (RMTFS_DMA_PAGES));
    } else {
      ReleaseModemDma (&ModemMetadataAddress, MODEM_METADATA_PAGES);
      ReleaseModemDma (&RmtfsDmaAddress, RMTFS_DMA_PAGES);
    }
    Print (L"DARWINBOOT24: modem DMA metadata=%lx rmtfs=%lx\\n",
           ModemMetadataAddress, RmtfsDmaAddress);
  }
  Stage = L"READY TO ENTER";
""",
    )
    once(
        "  if (AudioAddress != 0) { gBS->FreePages (AudioAddress, 16); }\n",
        """  ReleaseModemDma (&ModemMetadataAddress, MODEM_METADATA_PAGES);
  ReleaseModemDma (&RmtfsDmaAddress, RMTFS_DMA_PAGES);
  if (AudioAddress != 0) { gBS->FreePages (AudioAddress, 16); }
""",
    )
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("patch", type=Path)
    args = parser.parse_args()
    if args.original.resolve() in (args.output.resolve(), args.patch.resolve()):
        raise ValueError("output must be separate from original source")
    original = args.original.read_text()
    output = edit(original)
    args.output.write_text(output)
    path = "Platforms/Nothing/DarwinBootPkg/Driver/DarwinBoot.c"
    args.patch.write_text("".join(difflib.unified_diff(
        original.splitlines(keepends=True), output.splitlines(keepends=True),
        f"a/{path}", f"b/{path}",
    )))


if __name__ == "__main__":
    main()
