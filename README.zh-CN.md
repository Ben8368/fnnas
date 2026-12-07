# SM8250-UMI

面向 **小米 10（Umi）/ 高通骁龙 865（SM8250）** 的独立移动 Linux 适配项目。与小米、高通及 fnOS 官方无隶属或背书关系。[English](README.md)

- **ABL / Android Boot v2**：保留现有启动和原生 fnOS 安装路径。新构建必须单独验收。
- **fnOS ARM64**：用校验过的官方归档离线组装 Btrfs 镜像，不用社区 Debian 充当底包。
- **EDK2 / UEFI**：实验性。保留 EFI 诊断、横屏、内存图、FDT 和 USB 温重启回放证据；未验证完整 Linux EFI Stub、`ExitBootServices()` 或 fnOS UEFI 启动。
- **U-Boot、FIT、extlinux、GRUB**：规划项，无当前支持。Debian / Ubuntu 发行版接口预留，旧版 Debian 只保留外部历史资料。

**发布状态：** 新的 Linux 6.18.67 构建停在原有 TDM 补丁冲突。引导、镜像与真机覆盖范围见[迁移报告](docs/architecture/migration-report.md)。

```bash
./tools/device/info.sh
./tools/build/kernel.sh query auto
./tools/build/ci-build.sh --help
./tools/build/boot.sh --help
./tools/build/uefi.sh --help
./tools/build/image.sh --help
```

[内核与镜像构建](docs/xiaomi-umi/build.md) · [UEFI](boot/loaders/edk2/README.md) · [设备资料与证据](docs/xiaomi-umi/README.md) · [架构](docs/architecture/repository-layout.md) · [迁移报告](docs/architecture/migration-report.md) · [许可与出处](NOTICE.md)

构建不接触设备。未获得明确授权、未完成原厂 DTBO 预检时不得刷写。
