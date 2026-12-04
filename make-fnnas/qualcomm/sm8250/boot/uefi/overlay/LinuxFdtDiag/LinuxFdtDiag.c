// SPDX-License-Identifier: GPL-2.0-only
#include <PiDxe.h>
#include <Guid/Fdt.h>
#include <Library/BaseLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/FdtLib.h>
#include <Library/HobLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>
#include "LandscapeConsole.h"

#define BOOT_START  0xA0000000ULL
#define BOOT_END    0xB0000000ULL
#define MAX_FDT     SIZE_2MB
#define PAGE_RANGES 8

typedef struct {
  EFI_MEMORY_DESCRIPTOR  *Map;
  UINTN                  Size;
  UINTN                  Stride;
} MAP;

typedef enum {
  NoMatch, Partial, Static, NoMap
} COVERAGE;

typedef struct {
  CONST VOID  *Data;
  UINT32      Size;
  UINT32      Crc;
  UINTN       Banks;
  COVERAGE    Cover[2];
  BOOLEAN     ValidRanges;
} TREE;

STATIC CONST struct {
  UINT64  Start;
  UINT64  End;
} mTargets[] = {
  { 0x805D0000, 0x805F0000 }, // IPC SHM
  { 0x80700000, 0x80800000 }  // BOOT INFO
};

STATIC BOOLEAN
ReadMap (OUT MAP *Map)
{
  EFI_STATUS  Status;
  UINTN       Key;
  UINT32      Version;

  Status = gBS->GetMemoryMap (&Map->Size, NULL, &Key, &Map->Stride, &Version);
  if ((Status != EFI_BUFFER_TOO_SMALL) || (Map->Stride < sizeof (EFI_MEMORY_DESCRIPTOR)) ||
      (Map->Stride > SIZE_4KB) || (Map->Size > SIZE_1MB)) {
    return FALSE;
  }

  Map->Size += 8 * Map->Stride;
  Status = gBS->AllocatePool (EfiLoaderData, Map->Size, (VOID **)&Map->Map);
  if (EFI_ERROR (Status)) {
    return FALSE;
  }

  Status = gBS->GetMemoryMap (&Map->Size, Map->Map, &Key, &Map->Stride, &Version);
  return !EFI_ERROR (Status) && (Map->Stride >= sizeof (EFI_MEMORY_DESCRIPTOR)) &&
         (Map->Size % Map->Stride == 0);
}

STATIC BOOLEAN
Readable (IN CONST MAP *Map, IN UINT64 Start, IN UINT64 Size)
{
  CONST EFI_MEMORY_DESCRIPTOR  *Desc;
  UINTN                        Offset;
  UINT64                       End;

  for (Offset = 0; Offset < Map->Size; Offset += Map->Stride) {
    Desc = (CONST VOID *)((CONST UINT8 *)Map->Map + Offset);
    // This FD identity-maps the reserved boot window as RAM. Outside it,
    // refuse reserved/unknown/MMIO descriptors rather than dereference them.
    if ((!((Desc->Type == EfiReservedMemoryType) && (Start >= BOOT_START) &&
            (Start < BOOT_END) && (Size <= BOOT_END - Start)) &&
         ((Desc->Type < EfiLoaderCode) || (Desc->Type > EfiConventionalMemory))) ||
        ((Desc->Attribute & EFI_MEMORY_RP) != 0) ||
        (Desc->NumberOfPages > ((MAX_UINT64 - Desc->PhysicalStart) >> EFI_PAGE_SHIFT))) {
      continue;
    }

    End = Desc->PhysicalStart + LShiftU64 (Desc->NumberOfPages, EFI_PAGE_SHIFT);
    if ((Start >= Desc->PhysicalStart) && (Start < End) && (Size <= End - Start)) {
      return TRUE;
    }
  }

  return FALSE;
}

STATIC CONST CHAR16 *
Inspect (IN CONST MAP *Map, IN UINT64 Address, IN BOOLEAN Abl, OUT TREE *Tree)
{
  CONST VOID  *Data;
  UINT32      Size;

  if ((Address == 0) || ((Address & 7) != 0) ||
      (Abl && ((Address < BOOT_START) || (Address > BOOT_END - sizeof (FDT_HEADER)))) ||
      !Readable (Map, Address, sizeof (FDT_HEADER))) {
    return L"unreadable address";
  }

  Data = (CONST VOID *)(UINTN)Address;
  Size = FdtTotalSize (Data);
  if ((Size < sizeof (FDT_HEADER)) || (Size > MAX_FDT) ||
      (Abl && (Size > BOOT_END - Address)) || !Readable (Map, Address, Size) ||
      (FdtCheckHeader (Data) != 0)) {
    return L"invalid/unmapped FDT";
  }

  if (EFI_ERROR (gBS->CalculateCrc32 ((VOID *)Data, Size, &Tree->Crc))) {
    return L"CRC32 failed";
  }

  Tree->Data = Data;
  Tree->Size = Size;
  return L"header OK";
}

STATIC BOOLEAN
NextPage (VOID)
{
  EFI_INPUT_KEY  Key;
  UINTN          Event;

  if ((gST->ConIn == NULL) || (gST->ConIn->WaitForKey == NULL)) {
    return FALSE;
  }

  if (EFI_ERROR (gBS->WaitForEvent (1, &gST->ConIn->WaitForKey, &Event))) {
    return FALSE;
  }

  return !EFI_ERROR (gST->ConIn->ReadKeyStroke (gST->ConIn, &Key));
}

STATIC BOOLEAN
PropertyEquals (IN CONST VOID *Fdt, IN INT32 Node, IN CONST CHAR8 *Prop,
                IN CONST CHAR8 *Value, IN INT32 Size)
{
  INT32        Length;
  CONST VOID   *Data;

  Data = FdtGetProp (Fdt, Node, Prop, &Length);
  return (Data != NULL) && (Length == Size) && (CompareMem (Data, Value, Size) == 0);
}

STATIC BOOLEAN
Enabled (IN CONST VOID *Fdt, IN INT32 Node)
{
  INT32  Length;

  FdtGetProp (Fdt, Node, "status", &Length);
  return (Length == -FDT_ERR_NOTFOUND) || PropertyEquals (Fdt, Node, "status", "okay", 5) ||
         PropertyEquals (Fdt, Node, "status", "ok", 3);
}

STATIC UINT64
ReadCells (IN CONST UINT8 *Data, IN INT32 Cells)
{
  UINT64  Value;

  Value = Fdt32ToCpu (ReadUnaligned32 ((CONST VOID *)Data));
  if (Cells == 2) {
    Value = LShiftU64 (Value, 32) | Fdt32ToCpu (ReadUnaligned32 ((CONST VOID *)(Data + 4)));
  }

  return Value;
}

STATIC VOID
ObserveReserved (IN OUT TREE *Tree, IN UINT64 Start, IN UINT64 End,
                 IN COVERAGE Match)
{
  UINTN     I;
  COVERAGE  Result;

  for (I = 0; I < ARRAY_SIZE (mTargets); ++I) {
    if ((Start < mTargets[I].End) && (mTargets[I].Start < End)) {
      Result = ((Start <= mTargets[I].Start) && (End >= mTargets[I].End)) ? Match : Partial;
      if ((Result > Tree->Cover[I]) && (Match > NoMatch)) {
        Tree->Cover[I] = Result;
      }
    }
  }
}

STATIC BOOLEAN
ShowRange (IN OUT UINTN *Lines, IN CONST CHAR16 *Label, IN CONST CHAR8 *Kind, IN CONST CHAR8 *Name,
           IN UINT64 Start, IN UINT64 End)
{
  if ((*Lines != 0) && (*Lines % PAGE_RANGES == 0)) {
    DiagPrint (L"Press any key for more ranges.\r\n");
    if (!NextPage ()) {
      return FALSE;
    }

    DiagConsolePage ();
    DiagPrint (L"%s ranges [start,end):\r\n", Label);
  }

  ++*Lines;
  DiagPrint (L"%a %016lx..%016lx %.32a\r\n", Kind, Start, End, Name);
  return TRUE;
}

STATIC BOOLEAN
ScanTree (IN OUT TREE *Tree, IN CONST CHAR16 *Label)
{
  CONST VOID   *Fdt;
  CONST UINT8  *Reg;
  CONST CHAR8  *Kind;
  INT32        AddressCells, SizeCells, TupleBytes, Parent, Node, Length, Pass, Count, I;
  UINT64       Start, Size;
  BOOLEAN      Reserved;
  COVERAGE     Match;
  UINTN        Lines;

  Fdt = Tree->Data;
  Lines = 0;
  AddressCells = FdtAddressCells (Fdt, 0);
  SizeCells = FdtSizeCells (Fdt, 0);
  if ((AddressCells < 1) || (AddressCells > 2) || (SizeCells < 1) || (SizeCells > 2)) {
    return FALSE;
  }

  TupleBytes = (AddressCells + SizeCells) * 4;
  for (Pass = 0; Pass < 2; ++Pass) {
    Reserved = (Pass == 1);
    Parent = Reserved ? FdtPathOffset (Fdt, "/reserved-memory") : 0;
    if (Parent == -FDT_ERR_NOTFOUND) {
      break;
    }

    if ((Parent < 0) || (Reserved &&
        ((FdtGetProp (Fdt, Parent, "#address-cells", NULL) == NULL) ||
         (FdtGetProp (Fdt, Parent, "#size-cells", NULL) == NULL) ||
         (FdtAddressCells (Fdt, Parent) != AddressCells) || (FdtSizeCells (Fdt, Parent) != SizeCells) ||
         !PropertyEquals (Fdt, Parent, "ranges", "", 0)))) {
      return FALSE;
    }

    for (Node = FdtFirstSubnode (Fdt, Parent); Node >= 0; Node = FdtNextSubnode (Fdt, Node)) {
      if (!Enabled (Fdt, Node) || (!Reserved && !PropertyEquals (Fdt, Node, "device_type", "memory", 7))) {
        continue;
      }

      Match = NoMatch;
      Kind = "RAM";
      if (Reserved) {
        if (FdtGetProp (Fdt, Node, "reusable", NULL) != NULL) {
          Kind = "REUSE";
        } else if (FdtGetProp (Fdt, Node, "linux,cma-default", NULL) != NULL) {
          Kind = "CMA";
        } else if (FdtGetProp (Fdt, Node, "no-map", NULL) != NULL) {
          Kind = "NOMAP";
          Match = NoMap;
        } else {
          Kind = "RESV";
          Match = Static;
        }
      }

      Reg = FdtGetProp (Fdt, Node, "reg", &Length);
      if ((Reg == NULL) && Reserved && (Length == -FDT_ERR_NOTFOUND)) {
        continue; // Dynamic reservations have no fixed interval to compare.
      }

      if ((Reg == NULL) || (Length < 0) || (Length % TupleBytes != 0)) {
        return FALSE;
      }

      for (; Length >= TupleBytes; Length -= TupleBytes, Reg += TupleBytes) {
        Start = ReadCells (Reg, AddressCells);
        Size = ReadCells (Reg + AddressCells * 4, SizeCells);
        if (Size == 0) {
          continue;
        }

        if (Size > MAX_UINT64 - Start) {
          return FALSE;
        }

        if (Label != NULL) {
          if (!ShowRange (&Lines, Label, Kind, FdtGetName (Fdt, Node, NULL), Start, Start + Size)) {
            return FALSE;
          }
        } else if (Reserved) {
          ObserveReserved (Tree, Start, Start + Size, Match);
        } else {
          ++Tree->Banks;
        }
      }
    }

    if (Node != -FDT_ERR_NOTFOUND) {
      return FALSE;
    }
  }

  // The pinned Linux stub deletes these entries. List them, but do not count them as coverage.
  Count = FdtGetNumberOfReserveMapEntries (Fdt);
  if (Count < 0) {
    return FALSE;
  }

  for (I = 0; I < Count; ++I) {
    if ((FdtGetReserveMapEntry (Fdt, I, &Start, &Size) != 0) || (Size > MAX_UINT64 - Start)) {
      return FALSE;
    }

    if ((Label != NULL) && !ShowRange (&Lines, Label, "MEMRSV", "(stub removes)", Start, Start + Size)) {
      return FALSE;
    }
  }

  return TRUE;
}

STATIC VOID
Summary (IN CONST CHAR16 *Label, IN CONST TREE *Tree)
{
  STATIC CONST CHAR16  *CONST Names[] = { L"none", L"partial", L"static", L"no-map" };

  if (!Tree->ValidRanges) {
    DiagPrint (L"%s ranges: unavailable/invalid\r\n", Label);
    return;
  }

  DiagPrint (L"%s RAM tuples=%u IPC SHM=%s BOOT INFO=%s\r\n", Label, (UINT32)Tree->Banks,
         Names[Tree->Cover[0]], Names[Tree->Cover[1]]);
}

EFI_STATUS
EFIAPI
UefiMain (IN EFI_HANDLE ImageHandle, IN EFI_SYSTEM_TABLE *SystemTable)
{
  MAP                Map = { 0 };
  TREE               Abl = { 0 }, Efi = { 0 };
  EFI_HOB_GUID_TYPE  *Hob;
  VOID               *HobList;
  UINT64             AblAddress = 0, EfiAddress = 0;
  UINTN              I, Matches = 0;
  BOOLEAN            SameBytes;
  CONST CHAR16       *AblState, *EfiState;

  (VOID)ImageHandle;
  DiagConsoleStart ();
  DiagPrint (L"UMI_FDT_AUDIT v1 - read only, no Linux launch\r\n");
  if (!ReadMap (&Map)) {
    DiagPrint (L"Cannot bound FDT reads: EFI memory map unavailable.\r\n");
    if (Map.Map != NULL) {
      gBS->FreePool (Map.Map);
    }

    NextPage ();
    DiagConsoleStop ();
    return EFI_DEVICE_ERROR;
  }

  AblState = L"no entry-argument HOB";
  if (!EFI_ERROR (EfiGetSystemConfigurationTable (&gEfiHobListGuid, &HobList)) && (HobList != NULL)) {
    Hob = GetFirstGuidHob (&gSiliciumEntryArgHobGuid);
    if ((Hob != NULL) && (GET_GUID_HOB_DATA_SIZE (Hob) >= sizeof (AblAddress))) {
      AblAddress = ReadUnaligned64 (GET_GUID_HOB_DATA (Hob));
      AblState = Inspect (&Map, AblAddress, TRUE, &Abl);
    }
  }

  for (I = 0; I < SystemTable->NumberOfTableEntries; ++I) {
    if (CompareGuid (&SystemTable->ConfigurationTable[I].VendorGuid, &gFdtTableGuid)) {
      if (Matches++ == 0) {
        EfiAddress = (UINTN)SystemTable->ConfigurationTable[I].VendorTable;
      }
    }
  }

  EfiState = (Matches == 0) ? L"not published" : Inspect (&Map, EfiAddress, FALSE, &Efi);
  DiagPrint (L"ABL x0/HOB %016lx: %s\r\n", AblAddress, AblState);
  DiagPrint (L"EFI FDT GUID entries=%u (first)\r\n", (UINT32)Matches);
  DiagPrint (L"EFI table  %016lx: %s\r\n", EfiAddress, EfiState);
  if (Abl.Data != NULL) {
    DiagPrint (L"ABL bytes=%u crc32=%08x\r\n", Abl.Size, Abl.Crc);
    Abl.ValidRanges = ScanTree (&Abl, NULL);
  }

  if (Efi.Data != NULL) {
    DiagPrint (L"EFI bytes=%u crc32=%08x\r\n", Efi.Size, Efi.Crc);
    Efi.ValidRanges = ScanTree (&Efi, NULL);
  }

  SameBytes = FALSE;
  if ((Abl.Data != NULL) && (Efi.Data != NULL)) {
    SameBytes = (Abl.Size == Efi.Size) && (CompareMem (Abl.Data, Efi.Data, Abl.Size) == 0);
    DiagPrint (L"Comparison: %s\r\n", (Abl.Data == Efi.Data) ? L"same pointer" :
           SameBytes ? L"distinct pointers, equal bytes" : L"distinct bytes");
  } else {
    DiagPrint (L"Comparison: unavailable\r\n");
  }

  Summary (L"ABL", &Abl);
  Summary (L"EFI", &Efi);
  if (Matches > 1) {
    DiagPrint (L"Duplicate EFI entries: comparison is only for the first.\r\n");
  }

  DiagPrint (L"Coverage: one fixed tuple; REUSE/CMA/MEMRSV excluded.\r\n");
  DiagPrint (L"Photograph this summary. Press any key for ranges.\r\n");
  if (NextPage ()) {
    DiagConsolePage ();
    if (Abl.ValidRanges) {
      DiagPrint (L"ABL ranges [start,end):\r\n");
      ScanTree (&Abl, L"ABL");
    }

    if (Efi.ValidRanges) {
      if (SameBytes && Abl.ValidRanges) {
        DiagPrint (L"EFI ranges: identical to ABL.\r\n");
      } else {
        if (Abl.ValidRanges) {
          DiagPrint (L"Press any key for EFI ranges.\r\n");
          if (!NextPage ()) {
            goto Done;
          }

          DiagConsolePage ();
        }

        DiagPrint (L"EFI ranges [start,end):\r\n");
        ScanTree (&Efi, L"EFI");
      }
    }

    DiagPrint (L"End of read-only audit. Press any key to return.\r\n");
    NextPage ();
  }

Done:
  DiagConsoleStop ();
  gBS->FreePool (Map.Map);
  return EFI_SUCCESS;
}
