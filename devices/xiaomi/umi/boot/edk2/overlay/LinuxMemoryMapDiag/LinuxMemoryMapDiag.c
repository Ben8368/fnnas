// SPDX-License-Identifier: GPL-2.0-only
#include <Uefi.h>
#include <Library/DebugLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>

EFI_STATUS
EFIAPI
UefiMain (
  IN EFI_HANDLE        ImageHandle,
  IN EFI_SYSTEM_TABLE  *SystemTable
  )
{
  EFI_STATUS             Status;
  EFI_MEMORY_DESCRIPTOR  *Map;
  EFI_MEMORY_DESCRIPTOR  *Entry;
  UINTN                  MapSize;
  UINTN                  MapKey;
  UINTN                  DescriptorSize;
  UINT32                 DescriptorVersion;
  UINTN                  Index;
  UINTN                  Capacity;

  Map          = NULL;
  MapSize      = 0;
  MapKey       = 0;
  DescriptorSize = 0;
  Status       = gBS->GetMemoryMap (&MapSize, Map, &MapKey, &DescriptorSize, &DescriptorVersion);
  if (Status != EFI_BUFFER_TOO_SMALL || DescriptorSize < sizeof (EFI_MEMORY_DESCRIPTOR)) {
    Print (L"GetMemoryMap size query failed: %r\r\n", Status);
    return EFI_DEVICE_ERROR;
  }

  Capacity = MapSize + 8 * DescriptorSize;
  Status = gBS->AllocatePool (EfiLoaderData, Capacity, (VOID **)&Map);
  if (EFI_ERROR (Status)) {
    Print (L"AllocatePool failed: %r\r\n", Status);
    return Status;
  }

  MapSize = Capacity;
  Status = gBS->GetMemoryMap (&MapSize, Map, &MapKey, &DescriptorSize, &DescriptorVersion);
  if (EFI_ERROR (Status) || DescriptorSize < sizeof (EFI_MEMORY_DESCRIPTOR)) {
    Print (L"GetMemoryMap failed: %r\r\n", Status);
    gBS->FreePool (Map);
    return EFI_DEVICE_ERROR;
  }

  Print (L"UEFI_MEMORY_MAP version=%u descriptor_size=%u bytes=%u\r\n",
         DescriptorVersion, (UINT32)DescriptorSize, (UINT32)MapSize);
  DEBUG ((DEBUG_INFO, "UEFI_MEMORY_MAP version=%u descriptor_size=%u bytes=%u\n",
          DescriptorVersion, (UINT32)DescriptorSize, (UINT32)MapSize));
  for (Index = 0; Index < MapSize / DescriptorSize; ++Index) {
    Entry = (EFI_MEMORY_DESCRIPTOR *)((UINT8 *)Map + Index * DescriptorSize);
    Print (L"%03u type=%u start=0x%016lx pages=0x%lx attr=0x%016lx\r\n",
           (UINT32)Index, (UINT32)Entry->Type, Entry->PhysicalStart,
           Entry->NumberOfPages, Entry->Attribute);
    DEBUG ((DEBUG_INFO, "UEFI_MEMORY_MAP[%u] type=%u start=0x%016lx pages=0x%lx attr=0x%016lx\n",
            (UINT32)Index, (UINT32)Entry->Type, Entry->PhysicalStart,
            Entry->NumberOfPages, Entry->Attribute));
  }

  gBS->FreePool (Map);
  Print (L"Map captured before Linux handoff. Press any key to return.\r\n");
  if ((gST->ConIn != NULL) && (gST->ConIn->WaitForKey != NULL)) {
    EFI_INPUT_KEY Key;
    UINTN         EventIndex;
    Status = gBS->WaitForEvent (1, &gST->ConIn->WaitForKey, &EventIndex);
    if (!EFI_ERROR (Status)) {
      gST->ConIn->ReadKeyStroke (gST->ConIn, &Key);
    }
  }
  return EFI_SUCCESS;
}
