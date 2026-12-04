// SPDX-License-Identifier: GPL-2.0-only
#include <Uefi.h>
#include <Library/BaseMemoryLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/PrintLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>
#include <Protocol/GraphicsOutput.h>
#include <Protocol/HiiFont.h>
#include "LandscapeConsole.h"

VOID (*gDiagTee)(CONST CHAR16 *, UINTN);
BOOLEAN gDiagQuiet;

#define PANEL_WIDTH   1080U
#define PANEL_HEIGHT  2340U
#define FONT_WIDTH    1056U
#define FONT_HEIGHT   24U
#define SCALE         2U
#define STRIP_WIDTH   (FONT_HEIGHT * SCALE)
#define STRIP_HEIGHT  (FONT_WIDTH * SCALE)
#define LEFT_PAD      96U
#define TOP_PAD       56U
#define LINE_STEP     56U
#define PAGE_CHARS    2048U

STATIC EFI_GRAPHICS_OUTPUT_PROTOCOL  *mGop;
STATIC EFI_HII_FONT_PROTOCOL         *mFont;
STATIC EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *mGlyphs;
STATIC EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *mStrip;
STATIC CHAR16                         mPage[PAGE_CHARS];
STATIC UINTN                          mChars;
STATIC UINTN                          mLine;

STATIC BOOLEAN
PortraitMode (IN CONST EFI_GRAPHICS_OUTPUT_PROTOCOL *Gop)
{
  return (Gop != NULL) && (Gop->Mode != NULL) && (Gop->Mode->Info != NULL) &&
         (Gop->Mode->Info->HorizontalResolution == PANEL_WIDTH) &&
         (Gop->Mode->Info->VerticalResolution == PANEL_HEIGHT);
}

STATIC EFI_GRAPHICS_OUTPUT_PROTOCOL *
FindPanel (VOID)
{
  EFI_GRAPHICS_OUTPUT_PROTOCOL  *Candidate;
  EFI_GRAPHICS_OUTPUT_PROTOCOL  *Found;
  EFI_HANDLE                    *Handles;
  UINTN                         Count;
  UINTN                         Index;

  if (!EFI_ERROR (gBS->HandleProtocol (gST->ConsoleOutHandle, &gEfiGraphicsOutputProtocolGuid,
                                     (VOID **)&Candidate)) && PortraitMode (Candidate)) {
    return Candidate;
  }

  if (EFI_ERROR (gBS->LocateHandleBuffer (ByProtocol, &gEfiGraphicsOutputProtocolGuid,
                                       NULL, &Count, &Handles))) {
    return NULL;
  }

  Found = NULL;
  for (Index = 0; Index < Count; ++Index) {
    if (!EFI_ERROR (gBS->HandleProtocol (Handles[Index], &gEfiGraphicsOutputProtocolGuid,
                                       (VOID **)&Candidate)) && PortraitMode (Candidate)) {
      if (Found != NULL) {
        Found = NULL; // Do not pick an arbitrary output.
        break;
      }

      Found = Candidate;
    }
  }

  FreePool (Handles);
  return Found;
}

VOID
DiagConsoleStop (VOID)
{
  mGop = NULL;
  mFont = NULL;
  if (mGlyphs != NULL) {
    FreePool (mGlyphs);
    mGlyphs = NULL;
  }

  if (mStrip != NULL) {
    FreePool (mStrip);
    mStrip = NULL;
  }
}

STATIC BOOLEAN
ClearPanel (VOID)
{
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL  Black = { 0 };

  return PortraitMode (mGop) &&
         !EFI_ERROR (mGop->Blt (mGop, &Black, EfiBltVideoFill, 0, 0, 0, 0,
                              PANEL_WIDTH, PANEL_HEIGHT, 0));
}

VOID
DiagConsoleStart (VOID)
{
  if (EFI_ERROR (gBS->LocateProtocol (&gEfiHiiFontProtocolGuid, NULL, (VOID **)&mFont))) {
    return;
  }

  mGop = FindPanel ();
  if (mGop == NULL) {
    return;
  }

  mGlyphs = AllocatePool (FONT_WIDTH * FONT_HEIGHT * sizeof (*mGlyphs));
  mStrip = AllocatePool (STRIP_WIDTH * STRIP_HEIGHT * sizeof (*mStrip));
  if ((mGlyphs == NULL) || (mStrip == NULL) || !ClearPanel ()) {
    DiagConsoleStop ();
    return;
  }

  DiagPrint (L"Landscape 90 CCW | Umi EFI diagnostics\r\n");
}

VOID
DiagConsolePage (VOID)
{
  if (mGop != NULL) {
    if (!ClearPanel ()) {
      DiagConsoleStop ();
    }

    mChars = 0;
    mLine = 0;
    mPage[0] = L'\0';
  }
}

STATIC BOOLEAN
DrawLine (IN CHAR16 *Text)
{
  EFI_IMAGE_OUTPUT              Image;
  EFI_IMAGE_OUTPUT              *Blt;
  EFI_FONT_DISPLAY_INFO         Font;
  UINTN                         X;
  UINTN                         Y;
  UINTN                         Top;

  Top = TOP_PAD + LINE_STEP * mLine;
  if (!PortraitMode (mGop) || (Top > PANEL_WIDTH - STRIP_WIDTH)) {
    return FALSE;
  }

  if (*Text == L'\0') {
    ++mLine;
    return TRUE;
  }

  Image.Width = FONT_WIDTH;
  Image.Height = FONT_HEIGHT;
  Image.Image.Bitmap = mGlyphs;
  Blt = &Image;
  ZeroMem (&Font, sizeof (Font));
  Font.FontInfoMask = EFI_FONT_INFO_SYS_FONT | EFI_FONT_INFO_SYS_SIZE | EFI_FONT_INFO_SYS_STYLE;
  Font.ForegroundColor.Blue = 0xFF;
  Font.ForegroundColor.Green = 0xFF;
  Font.ForegroundColor.Red = 0xFF;
  ZeroMem (mGlyphs, FONT_WIDTH * FONT_HEIGHT * sizeof (*mGlyphs));
  if (EFI_ERROR (mFont->StringToImage (mFont, EFI_HII_OUT_FLAG_CLIP, Text, &Font,
                                      &Blt, 0, 0, NULL, NULL, NULL))) {
    return FALSE;
  }

  // Logical (x,y) maps to physical (y, panel_height-1-x).
  // The strip is row-major in portrait scanout order; only the glyph pixels
  // are transformed, not the GOP mode, framebuffer, splash, or system console.
  for (Y = 0; Y < STRIP_HEIGHT; ++Y) {
    for (X = 0; X < STRIP_WIDTH; ++X) {
      mStrip[Y * STRIP_WIDTH + X] =
        mGlyphs[(X / SCALE) * FONT_WIDTH + (STRIP_HEIGHT - 1 - Y) / SCALE];
    }
  }

  if (EFI_ERROR (mGop->Blt (mGop, mStrip, EfiBltBufferToVideo, 0, 0, Top,
                           PANEL_HEIGHT - LEFT_PAD - STRIP_HEIGHT, STRIP_WIDTH,
                           STRIP_HEIGHT, STRIP_WIDTH * sizeof (*mStrip)))) {
    return FALSE;
  }

  ++mLine;
  return TRUE;
}

VOID
EFIAPI
DiagPrint (IN CONST CHAR16 *Format, ...)
{
  VA_LIST  Args;
  CHAR16   Text[192];
  UINTN    Length;
  CHAR16   *Line;
  CHAR16   *End;

  VA_START (Args, Format);
  Length = UnicodeVSPrint (Text, sizeof (Text), Format, Args);
  VA_END (Args);
  if (gDiagTee != NULL) {
    gDiagTee (Text, Length);
  }
  if (gDiagQuiet) {
    return;
  }
  if (mGop == NULL) {
    Print (L"%s", Text);
    return;
  }

  if (Length >= PAGE_CHARS - mChars) {
    DiagConsoleStop ();
    gST->ConOut->ClearScreen (gST->ConOut);
    Print (L"%s%s", mPage, Text);
    return;
  }

  CopyMem (mPage + mChars, Text, (Length + 1) * sizeof (CHAR16));
  mChars += Length;
  for (Line = Text; *Line != L'\0'; Line = End) {
    for (End = Line; (*End != L'\0') && (*End != L'\r') && (*End != L'\n'); ++End) {
    }

    if (*End != L'\0') {
      *End++ = L'\0';
      if (*End == L'\n') {
        ++End;
      }
    }

    if (!DrawLine (Line)) {
      DiagConsoleStop ();
      gST->ConOut->ClearScreen (gST->ConOut);
      Print (L"%s", mPage);
      return;
    }
  }
}
