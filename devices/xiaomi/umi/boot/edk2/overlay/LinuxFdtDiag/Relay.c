// SPDX-License-Identifier: GPL-2.0-only
// Warm-reset relay, not a firmware USB driver. The pinned board SerialPortLib
// owns the ramoops ring, wraparound and barriers. Never address pstore here.
#include <Uefi.h>
#include <Library/BaseMemoryLib.h>
#include <Library/PrintLib.h>
#include <Library/SerialPortLib.h>
#include <Library/TimerLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include "LandscapeConsole.h"

EFI_STATUS EFIAPI UefiMain (EFI_HANDLE ImageHandle, EFI_SYSTEM_TABLE *SystemTable);

// Each DiagPrint call in this audit is one CRLF-terminated line. Store LF on
// the wire; prefix each line so the reader need not disclose other pstore data.
#define HEADER_SPACE 96
STATIC CHAR8   mFrame[HEADER_SPACE + SIZE_64KB + 96];
STATIC UINTN   mUsed;
STATIC CONST CHAR16 *mRecordError;

STATIC VOID
Record (CONST CHAR16 *Text, UINTN Length)
{
  UINTN I;
  CHAR8 *Out;

  if (mRecordError != NULL) {
    return;
  }
  if ((Length < 2) || (Text[Length-2] != L'\r') || (Text[Length-1] != L'\n')) {
    mRecordError = L"L1-line";
    return;
  }
  if (Length + 3 > SIZE_64KB - mUsed) {
    mRecordError = L"L2-full";
    return;
  }
  Out = &mFrame[HEADER_SPACE + mUsed];
  CopyMem (Out, "UFD|", 4);
  for (I = 0; I < Length - 2; ++I) {
    Out[4 + I] = (Text[I] >= 32 && Text[I] <= 126) ? (CHAR8)Text[I] : '?';
  }
  Out[4 + I] = '\n';
  mUsed += Length + 3;
}

STATIC BOOLEAN
Seal (CONST RELAY_CHECK *Check, BOOLEAN Complete)
{
  CHAR8  Header[HEADER_SPACE];
  UINT64 Id;
  UINTN  H, F, Total;
  UINT32 Crc;

  gDiagTee = NULL;
  if ((Check->TreeError != NULL) || (Check->MapError != NULL) || !Complete ||
      (mRecordError != NULL) || (mUsed == 0)) {
    DiagPrint (L"USB replay NOT saved: %s %s %s %s\r\n",
               Check->TreeError == NULL ? L"T0" : Check->TreeError,
               Check->MapError == NULL ? L"M0" : Check->MapError,
               Complete ? L"R0" : L"R1-scan",
               mRecordError != NULL ? mRecordError : (mUsed == 0 ? L"L3-empty" : L"L0"));
    if (Check->MapError != NULL) {
      DiagPrint (L"EFI page=%08lx type=%u (type only for M2/M3)\r\n", Check->MapPage, Check->MapType);
    }
    return FALSE;
  }
  if (EFI_ERROR (gBS->CalculateCrc32 (&mFrame[HEADER_SPACE], mUsed, &Crc))) {
    DiagPrint (L"USB replay NOT saved: L4-crc\r\n");
    return FALSE;
  }
  Id = GetPerformanceCounter ();
  H = AsciiSPrint (Header, sizeof (Header), "%cUFD1 BEGIN %016lx %u %08x%c", '\n', Id, (UINT32)mUsed, Crc, '\n');
  CopyMem (&mFrame[HEADER_SPACE - H], Header, H);
  F = AsciiSPrint (&mFrame[HEADER_SPACE + mUsed], 96, "UFD1 END %016lx%c", Id, '\n');
  Total = H + mUsed + F;
  if (SerialPortWrite ((UINT8 *)&mFrame[HEADER_SPACE - H], Total) != Total) {
    DiagPrint (L"USB replay NOT saved (console write failed).\r\n");
    return FALSE;
  }
  DiagPrint (L"USB replay ID %016lx (Volume Down + EFI_RESET_WARM to reader).\r\n", Id);
  return TRUE;
}

EFI_STATUS EFIAPI
RelayMain (EFI_HANDLE ImageHandle, EFI_SYSTEM_TABLE *SystemTable)
{
  gDiagTee = Record;
  gDiagSeal = Seal;
  return UefiMain (ImageHandle, SystemTable);
}
