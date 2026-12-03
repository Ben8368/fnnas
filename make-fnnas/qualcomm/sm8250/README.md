# FnNAS Qualcomm SM8250 构建

使用 `renas -b xiaomi-umi` 处理镜像，使用 `rekernel -b xiaomi-umi` 选择并编译内核。本目录提供 Qualcomm SM8250 的 ABL v2、内核、底包审计和组装实现。操作示例见 [UMI 构建指南](docs/xiaomi-umi/build.md)。

| 路径 | 职责 |
| --- | --- |
| [`sources/fnos-upstream.lock`](sources/fnos-upstream.lock) | 实际验证过的上游公开 fnOS ARM64 归档 |
| [`boards/xiaomi-umi.yml`](../../boards/xiaomi-umi.yml) | 显式选择的 `xiaomi-umi` 目标板及其引导与存储参数 |
| [`fnnas-files/`](../../fnnas-files/) | Qualcomm SM8250 和 Xiaomi Umi 的 [RootFS 文件层与覆盖顺序](docs/rootfs-overlays.md) |
| [`kernel/`](kernel/) | Linux 6.18.y 版本选择、Umi DTB 源码、ABL 补丁、CSOT 配置和 Debian 打包工具 |
| [`boot/abl-android-v2/`](boot/abl-android-v2/) | ABL 基线、overlay、v2 打包工具、诊断和测试 |
| [`boot/uefi/`](boot/uefi/) | 实验性 UEFI 上游锁定与 Linux-only 移植边界；目前未生成可启动镜像 |
| [`scripts/`](scripts/) | 获取、审计、提取、覆盖、构建、组装和校验 |

独立 Debian/Armbian 适配已退役。历史成品仅见外部 [`misaka-link/umi-linux` v2026-09-27](https://github.com/misaka-link/umi-linux/releases/tag/v2026-09-27)。
CSOT 构建配置位于 `kernel/config/csot/`，固定源码快照位于 `sources/`。

[构建指南](docs/xiaomi-umi/build.md)、[UEFI 状态](docs/xiaomi-umi/uefi/official-arm-iso-audit.md)与[发布流程](docs/xiaomi-umi/release.md)说明旁路 CI、Linux 6.18.y、公开锁定底包、本地提升及原生镜像组装。
历史 Debian 根文件系统只用于复现，不用于原生 fnOS。
