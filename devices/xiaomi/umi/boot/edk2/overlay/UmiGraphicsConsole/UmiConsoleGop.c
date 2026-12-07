// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "UmiConsoleGop.h"
#include <Library/MemoryAllocationLib.h>

#define PANEL_WIDTH  1080U
#define PANEL_HEIGHT 2340U
#define VIEW_WIDTH   PANEL_HEIGHT
#define VIEW_HEIGHT  PANEL_WIDTH

STATIC EFI_STATUS EFIAPI
QueryMode (EFI_GRAPHICS_OUTPUT_PROTOCOL *This, UINT32 Index, UINTN *Size,
           EFI_GRAPHICS_OUTPUT_MODE_INFORMATION **Info)
{
  if ((Index != 0) || (Size == NULL) || (Info == NULL)) {
    return EFI_INVALID_PARAMETER;
  }

  *Info = AllocateCopyPool (sizeof (**Info), This->Mode->Info);
  if (*Info == NULL) {
    return EFI_OUT_OF_RESOURCES;
  }

  *Size = sizeof (**Info);
  return EFI_SUCCESS;
}

STATIC EFI_STATUS EFIAPI
SetMode (EFI_GRAPHICS_OUTPUT_PROTOCOL *This, UINT32 Index)
{
  UMI_CONSOLE_GOP *Console = (UMI_CONSOLE_GOP *)This;

  return (Index == 0) ? Console->Panel->SetMode (Console->Panel, Index) : EFI_UNSUPPORTED;
}

STATIC BOOLEAN
FitsView (UINTN X, UINTN Y, UINTN Width, UINTN Height)
{
  return (X < VIEW_WIDTH) && (Y < VIEW_HEIGHT) && (Width <= VIEW_WIDTH - X) &&
         (Height <= VIEW_HEIGHT - Y);
}

STATIC EFI_STATUS EFIAPI
Blt (EFI_GRAPHICS_OUTPUT_PROTOCOL *This, EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Buffer,
     EFI_GRAPHICS_OUTPUT_BLT_OPERATION Operation, UINTN SourceX, UINTN SourceY,
     UINTN DestX, UINTN DestY, UINTN Width, UINTN Height, UINTN Delta)
{
  EFI_GRAPHICS_OUTPUT_PROTOCOL *Panel = ((UMI_CONSOLE_GOP *)This)->Panel;
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Pixels;
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Row;
  UINTN BufferX, BufferY, X, Y;
  EFI_STATUS Status;

  if ((Width == 0) || (Height == 0) ||
      ((Operation != EfiBltBufferToVideo) && (Operation != EfiBltVideoFill) &&
       (Operation != EfiBltVideoToBltBuffer) && (Operation != EfiBltVideoToVideo))) {
    return EFI_INVALID_PARAMETER;
  }

  if (((Operation != EfiBltBufferToVideo) && (Operation != EfiBltVideoFill) &&
       !FitsView (SourceX, SourceY, Width, Height)) ||
      ((Operation != EfiBltVideoToBltBuffer) && !FitsView (DestX, DestY, Width, Height))) {
    return EFI_INVALID_PARAMETER;
  }

  // Logical (x,y) becomes physical (y, PANEL_HEIGHT - 1 - x).
  if (Operation == EfiBltVideoToVideo) {
    return Panel->Blt (Panel, NULL, Operation, SourceY, PANEL_HEIGHT - SourceX - Width,
                       DestY, PANEL_HEIGHT - DestX - Width, Height, Width, 0);
  }

  if (Buffer == NULL) {
    return EFI_INVALID_PARAMETER;
  }

  if (Operation == EfiBltVideoFill) {
    return Panel->Blt (Panel, Buffer, Operation, 0, 0,
                       DestY, PANEL_HEIGHT - DestX - Width, Height, Width, 0);
  }

  BufferX = (Operation == EfiBltBufferToVideo) ? SourceX : DestX;
  BufferY = (Operation == EfiBltBufferToVideo) ? SourceY : DestY;
  if (Delta == 0) {
    Delta = Width * sizeof (*Pixels);
  }

  if ((Delta % sizeof (*Pixels) != 0) || (BufferX > Delta / sizeof (*Pixels)) ||
      (Width > Delta / sizeof (*Pixels) - BufferX) ||
      (Height > MAX_UINTN / Delta) || (BufferY > MAX_UINTN / Delta - Height)) {
    return EFI_INVALID_PARAMETER;
  }

  Pixels = AllocatePool (Width * Height * sizeof (*Pixels));
  if (Pixels == NULL) {
    return EFI_OUT_OF_RESOURCES;
  }

  if (Operation == EfiBltBufferToVideo) {
    for (Y = 0; Y < Height; ++Y) {
      Row = (EFI_GRAPHICS_OUTPUT_BLT_PIXEL *)((UINT8 *)Buffer + (BufferY + Y) * Delta) + BufferX;
      for (X = 0; X < Width; ++X) {
        Pixels[(Width - 1 - X) * Height + Y] = Row[X];
      }
    }

    Status = Panel->Blt (Panel, Pixels, Operation, 0, 0, DestY, PANEL_HEIGHT - DestX - Width,
                         Height, Width, Height * sizeof (*Pixels));
  } else {
    Status = Panel->Blt (Panel, Pixels, Operation, SourceY, PANEL_HEIGHT - SourceX - Width,
                         0, 0, Height, Width, Height * sizeof (*Pixels));
    if (!EFI_ERROR (Status)) {
      for (Y = 0; Y < Height; ++Y) {
        Row = (EFI_GRAPHICS_OUTPUT_BLT_PIXEL *)((UINT8 *)Buffer + (BufferY + Y) * Delta) + BufferX;
        for (X = 0; X < Width; ++X) {
          Row[X] = Pixels[(Width - 1 - X) * Height + Y];
        }
      }
    }
  }

  FreePool (Pixels);
  return Status;
}

EFI_GRAPHICS_OUTPUT_PROTOCOL *
UmiConsoleGop (OUT UMI_CONSOLE_GOP *Console, IN EFI_GRAPHICS_OUTPUT_PROTOCOL *Panel)
{
  if ((Panel == NULL) || (Panel->Mode == NULL) || (Panel->Mode->Info == NULL) ||
      (Panel->Mode->MaxMode != 1) || (Panel->Mode->Mode != 0) ||
      (Panel->Mode->Info->HorizontalResolution != PANEL_WIDTH) ||
      (Panel->Mode->Info->VerticalResolution != PANEL_HEIGHT)) {
    return Panel;
  }

  // GraphicsConsole uses this private view. The installed GOP still reports
  // the real framebuffer geometry and can be consumed directly by EFI apps.
  Console->Panel = Panel;
  Console->Info = (EFI_GRAPHICS_OUTPUT_MODE_INFORMATION){
    0, VIEW_WIDTH, VIEW_HEIGHT, PixelBltOnly, { 0, 0, 0, 0 }, 0
  };
  Console->Mode = (EFI_GRAPHICS_OUTPUT_PROTOCOL_MODE){
    1, 0, &Console->Info, sizeof (Console->Info), 0, 0
  };
  Console->View = (EFI_GRAPHICS_OUTPUT_PROTOCOL){ QueryMode, SetMode, Blt, &Console->Mode };
  return &Console->View;
}
