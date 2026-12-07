# Repository layout

| Layer | Location | Responsibilities |
| --- | --- | --- |
| Platform | [`platforms/qualcomm/sm8250`](../../platforms/qualcomm/sm8250) | Linux Stable selection, SoC patch stack, source snapshots and packaging utilities |
| Device | [`devices/xiaomi/umi`](../../devices/xiaomi/umi) | Board metadata, DTS, CSOT staging, Umi services, rootfs overlay, ABL preflight and EDK2 hardware overlay |
| Boot | [`boot`](../../boot) | Android v2 packer; experimental EDK2 build, source lock, package, diagnostics and tests |
| Distribution | [`distributions/fnos`](../../distributions/fnos) | Official donor audit, rootfs and initramfs assembly, base locks and OTA integration |
| Host entry points | [`tools`](../../tools) | Source/build/verify frontends, provenance/promotion and explicitly manual device tooling |

The immutable vendored source snapshots stay together under the platform's `sources/`: several include their original build/test trees as well as Umi-specific inputs. The Umi CSOT stage selects which snapshot to use; it does not run the old FnNAS build system. The maintained release profile keeps its existing TRIM kernel compatibility patches and optional OpenZFS packaging, but the kernel build does not mount or extract a distribution rootfs.

A new distribution would own its packages, services, disk layout and audit checklist. It may consume a verified kernel/DTB/modules bundle from the same platform/device, without inheriting fnOS's Btrfs or donor assumptions. Debian/Ubuntu have no active adapter here. New hardware should provide its own board data, DTS and tested boot compositions, not extend the Umi settings as defaults.
