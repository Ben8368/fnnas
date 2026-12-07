// SPDX-License-Identifier: GPL-2.0-only
#ifndef LINUX_FDT_DIAG_LANDSCAPE_H_
#define LINUX_FDT_DIAG_LANDSCAPE_H_

// Optional bounded transcript sink, installed only by the relay application.
extern VOID (*gDiagTee)(CONST CHAR16 *Text, UINTN Length);
extern BOOLEAN gDiagQuiet;
// NULL means this group passed. Values are evidence, never write permissions.
typedef struct {
  CONST CHAR16 *TreeError;
  CONST CHAR16 *MapError;
  UINT64       MapPage;
  UINT32       MapType;
} RELAY_CHECK;
extern BOOLEAN (*gDiagSeal)(CONST RELAY_CHECK *Check, BOOLEAN Complete);

VOID DiagConsoleStart (VOID);
VOID DiagConsolePage (VOID);
VOID DiagConsoleStop (VOID);
VOID EFIAPI DiagPrint (IN CONST CHAR16 *Format, ...);

#endif
