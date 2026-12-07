// SPDX-License-Identifier: GPL-2.0-only
#include "RelayBoard.h"
#include <Library/BaseMemoryLib.h>
#include <Library/FdtLib.h>

BOOLEAN
PropertyEquals (IN CONST VOID *Fdt, IN INT32 Node, IN CONST CHAR8 *Prop,
                IN CONST CHAR8 *Value, IN INT32 Size)
{
  INT32        Length;
  CONST VOID   *Data;

  Data = FdtGetProp (Fdt, Node, Prop, &Length);
  return (Data != NULL) && (Length == Size) && (CompareMem (Data, Value, Size) == 0);
}

// Diagnostic-only allowlist. ABL can replace the canonical root identity.
// See the handset's stock DTBO #11 and the CSOT ABL UBWC identity check.
// The two cell pairs below are exact, big-endian FDT bytes (including revision).
CONST CHAR16 *
RelayBoardError (CONST VOID *Fdt)
{
  STATIC CONST CHAR8 Canonical[] = "xiaomi,umi\0qcom,sm8250";
  STATIC CONST CHAR8 AblCompat[] = "qcom,kona-mtp\0qcom,kona\0qcom,mtp";
  STATIC CONST CHAR8 Model[] = "Qualcomm Technologies, Inc. xiaomi umi";
  STATIC CONST CHAR8 BoardId[] = { 0, 0, 0, 0x2b, 0, 0, 0, 0 };
  STATIC CONST CHAR8 MsmId[] = { 0, 0, 1, 0x64, 0, 2, 0, 1 };

  if (PropertyEquals (Fdt, 0, "compatible", Canonical, sizeof (Canonical))) {
    return NULL;
  }
  if (!PropertyEquals (Fdt, 0, "compatible", AblCompat, sizeof (AblCompat))) {
    return L"T2-compatible";
  }
  if (!PropertyEquals (Fdt, 0, "model", Model, sizeof (Model))) {
    return L"T2-model";
  }
  if (!PropertyEquals (Fdt, 0, "qcom,board-id", BoardId, sizeof (BoardId))) {
    return L"T2-board-id";
  }
  if (!PropertyEquals (Fdt, 0, "qcom,msm-id", MsmId, sizeof (MsmId))) {
    return L"T2-msm-id";
  }
  return NULL;
}
