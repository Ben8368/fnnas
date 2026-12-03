# 小米 10（Umi）原生 fnOS 入门

本文是当前推荐入口。独立 Debian 适配已退役，见 [legacy-debian.md](./legacy-debian.md)。

## 选择路径

| 目标 | 路径 |
|---|---|
| 安装并使用原生 fnOS | 继续本文，并严格按 `flash-acceptance.md` 操作 |
| 保留 Android，只验证内核 | [RAM 探针](./ram-probe.md) |
| 复现或维护镜像 | [构建指南](./build.md) |

## 前置条件

- 已解锁 BootLoader 的小米 10（代号 Umi）。
- 面板确认是 **CSOT**；SMS 面板没有已验证的原生 fnOS 镜像。
- 一台装有新版 `adb`、`fastboot` 的电脑，可靠 USB 数据线和稳定供电。
- 同一次构建输出的 `dtbo.img`、`boot.img`、`rootfs.img`、`SHA256SUMS` 和 `FLASH.md`。
- 已确认镜像摘要、目标设备和分区容量，并明确授权覆盖 `dtbo`、`userdata`、`boot`。

## 备份红线

写入 `userdata` 会删除 Android、应用和用户数据。先保留官方固件、可启动镜像、系统配置和用户数据，并准备 Fastboot 恢复路径。

以下分区禁止擦除、格式化或拿来试刷；丢失后本项目无法恢复 IMEI、基带或出厂校准数据：

```text
modemst1  modemst2  fsg  fsc  persist  mdm1m9kefs1  mdm1m9kefs2  mdm1m9kefs3
```

不要读取 `/sys/bus/nvmem/devices/qfprom0/nvmem`，也不要访问已断电外设的 MMIO。

## 安装

完整步骤、摘要校验、分区容量检查、RootFS sparse 转换和日志留存，以 [`flash-acceptance.md`](../../../../make-fnnas/qualcomm/sm8250/docs/flash-acceptance.md) 为准。

当前完整包使用**随包 DTBO**，默认顺序为：

```text
dtbo → userdata → boot → reboot
```

不要换用未通过本包校验的 DTBO，也不要刷 LineageOS 的 `boot.img`、`recovery.img` 或 `vbmeta.img`。任一步失败立即停止。

## 首次启动

启动后电脑应同时发现：

- USB NCM 网卡：电脑通过 DHCP 取得 `172.16.42.2/24`。
- USB ACM 串口：输出只读启动日志，不提供登录 shell。

在浏览器打开 <http://172.16.42.1:5666>，创建并登录 fnOS 管理员。若 NCM 已识别但 DHCP 未取到地址，只给该 USB 网卡临时设置 `172.16.42.2/24`，不要设置网关或 DNS。

发行镜像的 ACM 串口周期输出 `UMI_BOOTLOG/1`。调试镜像还可回放 journal；串口不接受账号登录。采集方法见[日常运维](./operations.md)。

## 下一步

- 连接、日志、电源与装后检查：[日常运维](./operations.md)
- 启动、USB、WebUI、WiFi 和屏幕问题：[故障排查](./troubleshooting.md)
- 自行构建与镜像组装：[构建指南](./build.md)
- 保留 Android 的诊断：[RAM 探针](./ram-probe.md)
- 已退役的独立 Debian 说明：[legacy-debian.md](./legacy-debian.md)
