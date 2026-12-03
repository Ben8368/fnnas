# Xiaomi Umi UEFI (experimental)

This directory pins the Umi UEFI source used for a Linux-only port. It does not change the current ABL Android Boot v2 default, build a flashable image, or enable persistent UFS boot. Fastboot RAM boot is the first intended device test.

## Locked source

`source-lock.json` fixes `reAAAq/uefi-umi` at `48bc41218c480519bfd299c22205f44e418df9d0` and every checked-out submodule. Run `./fetch-source.sh /path/to/uefi-umi` to clone that exact tree. The source retains its BSD-2-Clause-Patent license and copyright notices; it is fetched as a dependency rather than copied into this repository.

## Linux-only port boundary

The referenced upstream Umi profile is paired with UniXNU and includes `UniXNUPkg` and `DarwinBootPkg`. This project must not build, bundle, or redistribute XNU, IPSW, Apple-only binaries, or Darwin boot components. The upstream Umi package also describes a read-only RAM FAT payload; that is useful for early diagnostics but does not provide persistent UFS storage, GPT discovery, or a tested Linux EFI handoff. Do not reuse its Darwin memory labels or assumptions as a Linux memory map.

`prepare-linux-profile.py` creates a separately named `umiLinux` profile in a disposable pinned source clone. It filters DarwinBoot/UniXNU entries from the generated DSC/FDF/APRIORI inputs, removes unused Apple-oriented diagnostic components, enables the existing Umi GOP/button and RAM payload paths, and adds a small EFI memory-map diagnostic app. The generator emits an input/output digest manifest and stops if a forbidden component reference remains. Example:

```sh
uefi_tools=make-fnnas/qualcomm/sm8250/boot/uefi
"$uefi_tools/fetch-source.sh" /tmp/uefi-umi-source
(cd /tmp/uefi-umi-source && ./setup_env.sh -p apt)
python3 "$uefi_tools/prepare-linux-profile.py" /tmp/uefi-umi-source
"$uefi_tools/build-linux-ram-experiment.sh" /tmp/uefi-umi-source
```

The generated profile is diagnostic-only. Its first intended device scope is a Fastboot-loaded Android Boot wrapper using the locked upstream `umi.toml` format; it enters UEFI, displays inherited GOP, reports the memory map, and returns through the existing recovery path. It must not write any device partition or alter the proven Android Boot v2 default path.

The upstream `Building.md` recommends Linux for this UEFI builder. The Linux-only Umi overlay is still experimental until it builds from a clean pinned clone and passes static FV inspection, Fastboot RAM boot, and on-device memory-map review.

## Acceptance gates

| Area | State |
| --- | --- |
| Source/submodule pinning and license provenance | Pinned; fetch helper added |
| Linux-only DSC/FDF and Umi overlay | Generator and static component filter implemented; no UEFI image is claimed |
| BootShim Android Boot v2 packaging | Uses pinned upstream builder config; not built, RAM boot gate remains open |
| GOP and physical-key inventory | Existing upstream drivers included by profile generator; not qualified in a Linux-only build |
| Memory map | Diagnostic app and upstream descriptor map included; Linux handoff map not audited |
| EFI diagnostic app | Linux-only memory map reader added; not compiled or run on device |
| Linux EFI Stub, DTB, initramfs, ExitBootServices | Not tested |
| UFS DXE / block I/O / ESP / GRUB | Not implemented |
| Persistent install and OTA kernel selection | Not implemented |

The official ARM ISO inspection is recorded in [the ISO audit](../../docs/xiaomi-umi/uefi/official-arm-iso-audit.md). It has an ARM64 EFI installer, but no Xiaomi Umi DTB and is not Umi boot evidence.
