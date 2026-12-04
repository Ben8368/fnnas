// SPDX-License-Identifier: GPL-2.0-only
#include <PiDxe.h>
#include <Guid/Fdt.h>
#include <Library/BaseLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/FdtLib.h>
#include <Library/HobLib.h>
#include <Library/UefiBootServicesTableLib.h>

// The pinned BaseFdtLib includes libfdt's full validator, but its EDK2
// interface exposes only FdtCheckHeader. Native AArch64 size_t is UINTN.
extern int fdt_check_full (const void *Fdt, UINTN BufSize);

EFI_STATUS EFIAPI
PublishAblFdt (IN EFI_HANDLE ImageHandle, IN EFI_SYSTEM_TABLE *SystemTable)
{
  EFI_HOB_GUID_TYPE     *Hob;
  UINT64                Address;
  UINTN                 Index, Pages;
  CONST VOID            *Source;
  UINT32                Size;
  EFI_PHYSICAL_ADDRESS  Copy;
  EFI_STATUS            Status;

  for (Index = 0; Index < SystemTable->NumberOfTableEntries; ++Index) {
    if (CompareGuid (&SystemTable->ConfigurationTable[Index].VendorGuid, &gFdtTableGuid)) {
      return EFI_ALREADY_STARTED;
    }
  }

  Hob = GetFirstGuidHob (&gSiliciumEntryArgHobGuid);
  if ((Hob == NULL) || (GET_GUID_HOB_DATA_SIZE (Hob) < sizeof (Address))) {
    return EFI_NOT_FOUND;
  }

  Address = ReadUnaligned64 (GET_GUID_HOB_DATA (Hob));
  // Umi MemoryMapLib identity-maps the entire ABL boot window as reserved RAM.
  if (((Address & 7) != 0) || (Address < 0xA0000000ULL) ||
      (Address > 0xB0000000ULL - sizeof (FDT_HEADER))) {
    return EFI_COMPROMISED_DATA;
  }

  Source = (CONST VOID *)(UINTN)Address;
  Size = FdtTotalSize (Source);
  if ((Size < sizeof (FDT_HEADER)) || (Size > SIZE_2MB) ||
      (Size > 0xB0000000ULL - Address) || (FdtCheckHeader (Source) != 0)) {
    return EFI_COMPROMISED_DATA;
  }

  Pages = EFI_SIZE_TO_PAGES (Size);
  Copy = 0;
  Status = gBS->AllocatePages (AllocateAnyPages, EfiACPIReclaimMemory, Pages, &Copy);
  if (EFI_ERROR (Status)) {
    return Status;
  }

  CopyMem ((VOID *)(UINTN)Copy, Source, Size);
  if (fdt_check_full ((VOID *)(UINTN)Copy, Size) != 0) {
    Status = EFI_COMPROMISED_DATA;
  } else {
    Status = gBS->InstallConfigurationTable (&gFdtTableGuid, (VOID *)(UINTN)Copy);
  }

  if (EFI_ERROR (Status)) {
    gBS->FreePages (Copy, Pages);
  }

  return Status;
}
