// SPDX-License-Identifier: GPL-2.0-only
#ifndef UMI_RELAY_BOARD_H_
#define UMI_RELAY_BOARD_H_
#include <Uefi.h>

BOOLEAN PropertyEquals (CONST VOID *Fdt, INT32 Node, CONST CHAR8 *Prop, CONST CHAR8 *Value, INT32 Size);
CONST CHAR16 *RelayBoardError (CONST VOID *Fdt);
#endif
