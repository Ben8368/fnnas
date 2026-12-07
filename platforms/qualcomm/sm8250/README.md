# Qualcomm SM8250 platform

- `kernel/`: Linux Stable selection, SoC patch policy and package helpers.
- `sources/`: immutable Armbian, display/board and TRIM snapshots; the Umi device layer selects its build inputs.
- Umi-specific DTS, configuration and overlays live under [the device](../../../devices/xiaomi/umi). fnOS archive locks and assembly live under [the distribution](../../../distributions/fnos).

Use [the source-lock inventory](../../../docs/architecture/source-locks.md) for origins and per-component license boundaries.
