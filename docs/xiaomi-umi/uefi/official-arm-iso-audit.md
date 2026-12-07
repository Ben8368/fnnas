# 飞牛 ARM64 UEFI 安装 ISO 静态审计

状态：仅完成镜像身份和内容静态检查；不是小米 10 / SM8250 UEFI 启动验收，也不是安装介质兼容性认证。

## 镜像身份

| 项目 | 值 |
| --- | --- |
| 官方下载页 | <https://fnnas.com/download-arm> |
| 文件名 | `fnos_Mainland-PE_arm_1.2.1011_armsr_3133.iso` |
| 文件大小 | `3,201,017,856` bytes |
| 官方页面 MD5 | `1e2073528f7ffee774012a6a9646bd98` |
| 本地计算 MD5 | `1e2073528f7ffee774012a6a9646bd98` |
| 本地计算 SHA-256 | `11b5fb1948e3bcf35944cf447badaad01f589038ad652b8d230c74904fe8d31b` |

本地文件位于下载目录 `C:\Users\ben.luo\Downloads\fnos_Mainland-PE_arm_1.2.1011_armsr_3133.iso`。ISO 已只读挂载检查，检查后卸载；没有向设备分区写入。

## 检查结果

- ISO 有 ARM64 EFI 启动文件：`EFI/boot/BOOTAA64.EFI`、`EFI/boot/grubaa64.efi`；GRUB 配置启动 `/install.a64/vmlinuz` 和对应 initrd。
- 系统元数据标识 Debian Trixie / 13.2。内核包为 `linux-image-6.12.57+deb13-arm64`，内核配置启用 EFI Stub、Qualcomm 架构支持、ARM SMMU 和 Btrfs；UFS QCOM、QMP UFS PHY、SM8250 GCC 和 pinctrl 配置为模块。
- 包含 SM8250 HDK/MTP、Sony EDO、Xiaomi Elish 与 Pipa 等 DTB；未发现 Xiaomi Mi 10（Umi）DTB。
- 这是用于特定 ARM 设备的安装 ISO。即使包含 ARM64 EFI 应用及通用内核，也不能据此认定可在 Umi 上启动。此 ISO 内核为 6.12.57，与当前 Umi 6.18.y 内核和已观察到的 OTA 内核包不同；不能替代 Linux 6.18.y 的 SM8250/Umi 硬件兼容性审计。

后续审计官方内核包时，应从官方 ISO/更新包固定原始字节 SHA-256，并逐项提取内核配置、Umi DTB、initramfs、模块字节与 vermagic、固件、EFI 文件及维护脚本。尚未完成的项目保持 experimental。
