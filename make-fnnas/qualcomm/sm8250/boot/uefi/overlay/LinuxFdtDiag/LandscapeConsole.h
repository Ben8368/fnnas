// SPDX-License-Identifier: GPL-2.0-only
#ifndef LINUX_FDT_DIAG_LANDSCAPE_H_
#define LINUX_FDT_DIAG_LANDSCAPE_H_

VOID DiagConsoleStart (VOID);
VOID DiagConsolePage (VOID);
VOID DiagConsoleStop (VOID);
VOID EFIAPI DiagPrint (IN CONST CHAR16 *Format, ...);

#endif
