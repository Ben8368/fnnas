# Umi UEFI 封装对照真机记录（2026-12-04）

测试于 12:54–12:58（Asia/Shanghai）在小米 10（Umi）进行。设备处于 ABL Fastboot，预检返回 `product=umi`、`unlocked=yes`、`is-userspace=no`。四次均使用 `fastboot boot` 临时下发，随后正常重启回原 fnOS。期间未刷写分区。

## 构建溯源

- FnNAS 构建脚本对应提交 `b0223e55658d0c68b4e99c3ecbf8f9bf8a8293e3`。实际构建时改动尚未提交，日志记录的工作区 HEAD 为 `e9084ebc7e45032086d70ef2276f2df0a5207fc4`。提交前已逐一核对构建脚本、Profile 生成器、封装工具、来源校验脚本和来源锁文件与日志中的 SHA-256。
- 上游 UEFI 源码提交为 `48bc41218c480519bfd299c22205f44e418df9d0`，Profile 为 `umiLinux DEBUG CLANGPDB AARCH64`。本地 UEFI 固件构建校验了 51 个 PE 映像，在同一源码目录重跑后四个引导镜像的 SHA-256 一致。本轮固件构建没有 Linux 内核包。
- 四个镜像共享 BootShim、FD、CSOT DTB 和 8 MiB FAT16 ramdisk。测试前逐一核对镜像 SHA-256。

## 真机结果

| 镜像后缀 | 镜像 SHA-256 | ABL 启动返回 |
| --- | --- | --- |
| `v2-4096-abl-addresses` | `0f2032a10e131650c15e32a26c9d276dd66d7ba2f0c06260083f46806d103d76` | `Booting OKAY` |
| `v2-4096-upstream-addresses` | `764017157967b6b63efe37a0f7623b3696e90f95a205c4ee8a82e35673b0e0e0` | `Failed to load/authenticate boot image: Load Error` |
| `v2-2048` | `891a34ff7bbc5b4875a297857a472e89215708c6ed2391d13a39008f336cfec3` | `Load Error` |
| `v1-2048` | `e4098f5e8e1f0df8b200a26a6e96e9e547fb6dc3026eded99b2530cce883cf7e` | `Load Error` |

两份 v2/4096 镜像只更改了头部加载地址基值，ABL 从 `Load Error` 变为 `OKAY`。四次在约 20 秒的 USB 采样窗口内均保持 Fastboot 枚举，最后仍返回 `product=umi` 和 `is-userspace=no`。现场报告出现过黑屏或闪屏，无法归到某一次尝试。BootShim 执行和 UEFI 接管仍待确认。

正常重启后，串口回放确认恢复系统内核版本为 `6.18.66-csot90-sm8250`，原 fnOS WebUI 通过 USB NCM 返回 HTTP 200。系统归档了 `/var/lib/systemd/pstore/console-ramoops-0`，现有 SSH 凭据未能读取原始文件，尚未核对 `UMI0` 和 `UMI1`。经 UEFI 的 Linux 交接、fnOS 启动和 OTA 均未验证。

## 原始证据索引

完整固件、构建与审计日志保存在本地外部归档 `uefi-wrapper-build-20261204/`，真机日志保存在 `uefi-wrapper-fastboot-20261204-125440/`。两个目录均位于 `D:\fnnas-evidence-archive\`，各有一份已校验的 `SHA256SUMS`。仓库保留以下关键原始文件的摘要。

| 原始文件 | SHA-256 |
| --- | --- |
| `uefi-wrapper-build-20261204/build.log` | `ac5888d26ad9b38473622a875292c0ff4a4aa991a6af4d11c1404858509f33ff` |
| `uefi-wrapper-build-20261204/audit.log` | `17e5a823f68547805f8470e5b90d8d5438f13fe983847b34b1b6aa199546da2c` |
| `uefi-wrapper-fastboot-20261204-125440/v2-4096-abl-addresses.log` | `949b74ddfa1488ec3163907c4a997f713ec0d66f9cf36a3171ccfab5d303db9b` |
| `uefi-wrapper-fastboot-20261204-125440/recovery.log` | `78c6e662655f5c66ae9fe190c20e9765ac0b19e73f40a0103cfb2dae71414c74` |
| `uefi-wrapper-fastboot-20261204-125440/post-reboot-console.log.system` | `ca2785a1234a92b1f37575fd83b2a24850535c518c499c982e4a509d9f94c89c` |
