// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once

#include <Uefi.h>
#include <Protocol/GraphicsOutput.h>

typedef struct {
  EFI_GRAPHICS_OUTPUT_PROTOCOL                  View;
  EFI_GRAPHICS_OUTPUT_PROTOCOL_MODE             Mode;
  EFI_GRAPHICS_OUTPUT_MODE_INFORMATION          Info;
  EFI_GRAPHICS_OUTPUT_PROTOCOL                  *Panel;
} UMI_CONSOLE_GOP;

EFI_GRAPHICS_OUTPUT_PROTOCOL *
UmiConsoleGop (OUT UMI_CONSOLE_GOP *Console, IN EFI_GRAPHICS_OUTPUT_PROTOCOL *Panel);
