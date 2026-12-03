# 小米 10（Umi）原生 fnOS 日常运维

## USB NCM 与 ACM

一根 USB 数据线同时提供两条通道：

- **NCM 网卡**：设备地址 `172.16.42.1`，电脑通常由 DHCP 取得 `172.16.42.2/24`。WebUI 为 <http://172.16.42.1:5666>。
- **ACM 串口**：Windows 为 `COMx`，Linux 通常为 `/dev/ttyACM0`，参数 `115200 8N1`。发行镜像只输出 `UMI_BOOTLOG/1`，没有 getty、登录提示或 shell。

若 NCM 已枚举但 DHCP 失败，只给 USB 网卡临时设置 `172.16.42.2/24`，不设网关和 DNS。NCM 未枚举时，手配地址没有作用。

原生 CSOT 配置可在 USB 设备模式与 Host 模式间切换。外接盘读取、卸载和切回 NCM/ACM 的完整验收步骤见 [`flash-acceptance.md`](../../../../make-fnnas/qualcomm/sm8250/docs/flash-acceptance.md#usb-host-与设备模式往返)。

## 采集 USB 启动日志

安装 `pyserial` 后，从仓库根目录运行：

```bash
python make-fnnas/qualcomm/sm8250/scripts/capture-usb-console.py umi-console.log
```

采集器会在 USB 重枚举后继续追加内容，并把连接事件写入 `.events` 文件。`native-debug` 和 `native-local-debug` 镜像枚举为 `umi-journal`；采集器会请求回放本次启动 journal 后持续跟随。Windows 也可使用：

```powershell
.\make-fnnas\qualcomm\sm8250\scripts\open-usb-console.ps1
```

串口可能包含设备状态和日志，外发前先脱敏。

## WebUI 与电源操作

首次打开 <http://172.16.42.1:5666> 创建管理员。后续通过 WebUI 管理存储、用户、共享和应用。

在有 root 权限的管理会话中使用板级电源工具：

```bash
umi-power reboot
umi-power poweroff
umi-power fastboot
```

进入 Fastboot 后，应确认电脑识别到目标设备，再重启回 fnOS。不要用直接写寄存器代替该工具。

## 查看 journal

```bash
journalctl --list-boots
journalctl -b -k --no-pager
journalctl -b --no-pager
journalctl -b -1 --no-pager
journalctl -b -t umi-power
ls -l /var/lib/systemd/pstore/
```

ACM 枚举前的内核记录会在 journald 收录后由调试镜像回放。固件或 Bootloader 输出、未进入 journal 的应用日志，以及已轮转记录不在该流中。

## 安装后检查

至少确认以下项目，并保留镜像摘要、源码提交、Linux 提交和实际结果：

- WebUI 可创建管理员、登录并在重启后恢复。
- NCM 与 ACM 均可用，启动摘要中的内核、RootFS、DTBO 和 USB 状态符合本次构建。
- `journalctl -b -p warning`、失败服务和 pstore 已检查；缺失日志不等于没有错误。
- 根 Btrfs、GPT、UFS LUN 和数据卷与预期布局一致；只在明确核对的测试盘上做写入。
- Fastboot 往返后仍能进入同一套 fnOS，WebUI 和存储可用。

完整装后验收见 [`flash-acceptance.md`](../../../../make-fnnas/qualcomm/sm8250/docs/flash-acceptance.md)。系统盘与数据卷边界见 [`umi-storage-layout.md`](../../../../make-fnnas/qualcomm/sm8250/docs/umi-storage-layout.md)。

## 升级

升级前备份系统配置、Boot、数据卷和 ACL，记录当前 `uname -r`、模块、固件、DTBO、GPT 与根 UUID。升级后逐项对比，不把“WebUI 可打开”视为完整通过。

目前仅观察到 fnOS `1.1.31 → 1.2.1202` 的官方混合包完成安装和重启，实际仍启动 Umi 内核；原始包摘要、非空数据卷恢复演练等仍待补齐。该观察不等于任意版本 OTA 已受支持。流程与边界见 [原生 OTA](./native-ota.md)。
