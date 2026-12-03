# FnNAS Qualcomm SM8250 · 小米 10（UMI）

本页记录 FnNAS 对 Qualcomm SM8250 的适配。首个目标设备为小米 10，板级 ID 为 `xiaomi-umi`，手机代号为 `umi`。有关 Amlogic、Allwinner 和 Rockchip 的安装与构建，请参阅 [FnNAS 中文主文档](../../../../README.cn.md)。

`Ben8368/fnnas` 的 `main` 跟随 `ophub/fnnas`，UMI 开发位于 `codex/qualcomm-sm8250`。通过 `renas -b xiaomi-umi` 处理镜像，通过 `rekernel -b xiaomi-umi` 查询和编译 Linux `6.18.y`。`locked` 用于复现 `6.18.60`。[FnNAS 许可证](../../../../LICENSE) · [源码与版权声明](../../../../NOTICE.md)

---

## 项目与源码来源

UMI 适配来自 `Ben8368/fnos-xiaomi-umi`，硬件与引导基线来自 `misaka-link/umi-linux` 的 `v2026-09-27`。项目结构和构建入口直接对齐 [FnNAS 上游](https://github.com/ophub/fnnas)，并在此基础上实现小米 10 的 ABL v2、DTBO、内核及 initramfs 板级适配。[适配来源](https://github.com/Ben8368/fnos-xiaomi-umi) · [硬件基线](https://github.com/misaka-link/umi-linux/releases/tag/v2026-09-27)

### 硬件与源码参考项目

| 参考仓库 | 参考方向与用途 |
|---|---|
| [`misaka-link/umi-linux`](https://github.com/misaka-link/umi-linux) | **本项目起点基线**：已真机验证的小米 10 Debian 13 引导链（ABL `__symbols__` + `/abl_ovf` 锚点、`qcom,kona` compatible 修复）、QCA6390 WiFi 6、USB NCM/ACM 双通道、Adreno 650 GPU、Venus 硬编解、PM8150B 充电控制与息屏服务 |
| [`colorgarden/umi-mainline`](https://github.com/colorgarden/umi-mainline) | 小米 10（`umi`）主线内核适配参考：DSI 面板显示、背光控制、ST FTS 触摸屏、电池/热敏电阻与设备树改进 |
| [`LineageOS/android_kernel_xiaomi_sm8250`](https://github.com/LineageOS/android_kernel_xiaomi_sm8250) | 小米 SM8250 下游内核与板级硬件定义参考（GPIO、电源域、传感器、面板时序与外设参数核对） |

---

## 选择路径

| 目标 | 入口 |
|---|---|
| 安装当前原生 fnOS | [入门](./getting-started.md) → 随包 `FLASH.md` |
| 日常运维与排障 | [运维](./operations.md) · [排障](./troubleshooting.md) |
| 保留 Android 做内核诊断 | [RAM 探针](./ram-probe.md) |
| 自行构建 / 发布 | [构建](./build.md) · [发布](./release.md) |
| 历史 Debian（已退役） | [外链说明](./legacy-debian.md) |

## 原生 fnOS 适配架构

`renas -b xiaomi-umi` 审计官方 ARM64 底包并组装原生镜像；默认 CSOT 90 Hz。历史 Debian 使用 ext4；原生 fnOS 使用已审计 donor 的 Btrfs 顶层根。此布局不表示任意 OTA 组合均已受支持。

```
上电 → BootROM / XBL → 小米 ABL（需已解锁 BootLoader）
  │
  ├──→ boot 分区   （Android boot header v2）
  │       ├─ Linux 6.18.y 内核（含 qcom,kona 适配补丁）
  │       ├─ umi DTB（带 __symbols__ 与 /abl_ovf 锚点树，仅 CSOT 原生面板）
  │       └─ initramfs（挂载根分区 + 手机启用层注入：模块 / 固件 / 高通服务）
  │
  ├──→ dtbo 分区   （原生完整包用随包已校验 DTBO；stock-DTBO 调试档保留原厂）
  │
  └──→ UFS userdata 分区（原生 fnOS：Btrfs）→ WebUI 5666
```

### 当前状态（分开记录）

| 范围 | 状态 |
|---|---|
| 内核 / 显示 / USB | CSOT 60/90 Hz 有 RAM 探针与原生安装记录；默认发布档位 `csot-90` |
| 原生 fnOS 用户态 | 完整包刷写、WebUI、存储与重启恢复已有真机记录 |
| OTA | 仅观察到 `1.1.31 → 1.2.1202` 混合包后继续启动 Umi 内核；其他组合另验 |
| 实验内核 `lab-60` / `lab-90` | PD/PPS/NFC 已集成，目标 fnOS 上仍需分别验收 |

细节见 [发布状态](./release.md)、[原生 OTA](./native-ota.md)、[实验配置](../../../../make-fnnas/qualcomm/sm8250/kernel/config/csot/README.md)。

---

## 一、基线能力矩阵（现有硬件支持情况）

以下按默认发布配置与可选实验配置分别列出能力和验证状态。除特别标注外，目标系统为 Debian 13 + Linux 6.18.60；这些结果不代表 fnOS 用户态已集成。

### ✅ 已验证可用

| 子系统 | 状态 |
|---|---|
| **CPU / 内存** | 8 核（4×A55 1.80 GHz + 3×A77 2.42 GHz + 1×A77 2.84 GHz）+ LPDDR5。内核默认 `schedutil`，可按用户态策略覆盖 |
| **UFS 存储** | 整盘可用，`resize2fs` 后可将 `userdata`（`/dev/sda34`）全部空间提供给系统 |
| **WiFi（QCA6390 / ath11k）** | **WiFi 6（802.11ax，2.4/5 GHz）**，`wlan0`，支持修改 MAC |
| **USB 有线网卡（NCM）** | 插上电脑即出网卡，**Windows 免驱**（自带 `usbncm.inf`），设备侧 `172.16.42.1`，实测 **426 Mbps** |
| **USB 串口控制台（ACM）** | 同一根 USB 线提供串口（115200）。当前镜像在串口首次设置 root 密码，之后凭密码登录。`v2026-09-27` 基线镜像支持免密串口。 |
| **GPU（Adreno 650）** | `/dev/dri/renderD128` + `card1`；**Vulkan 1.3**（Turnip）、**OpenGL 4.6 Core**、**GLES 3.2**；支持 devfreq 多档调频 |
| **视频编解码（Venus）** | `/dev/video0`（解码）+ `/dev/video1`（编码）；**H.264 / HEVC 硬解、H.264 硬编**（NV12）；适合 NAS 媒体转码场景 |
| **电池 / 充电保护** | PM8150B 电量计 + SMB2 充电器；电量可读、**充电区间滞回可控**（默认充到 70% 停、掉到 65% 复充，适合长插电 NAS） |
| **屏幕显示（CSOT）** | 原生 DRM/DSI 显示，1080×2340 @ **60 Hz 或 90 Hz**（构建时选择）；两档均已在 CSOT 真机 Fastboot RAM 启动，看到横屏控制台。显示适配参考 [`colorgarden/umi-mainline`](https://github.com/colorgarden/umi-mainline) |
| **屏幕息屏** | 原生显示版屏蔽历史 GPIO `panel-off` 服务，使用 `consoleblank=60` 关闭控制台显示，避免旧服务抢占面板 |
| **Docker / 容器** | 内核选项完备（含 AppArmor 进 `CONFIG_LSM`） |
| **异常兜底** | `umi-bcb-early` 写 `misc` 分区，异常重启/崩溃自动落 TWRP；开机自动采集诊断快照到 `/data/diag/` |

### 🧪 可选实验内核（非默认发布配置）

| 能力 | 状态 |
|---|---|
| **有线固定 PD / BQ25970 PPS** | 实验 DTS 与内核驱动已集成；目标机的 PD/PPS 保护、温度与恢复行为尚待验收 |
| **充电泵硬件 watchdog** | PPS 驱动使用 BQ25970 的 30 秒硬件计时器；主机回归覆盖超时锁存读取需返回 `-ETIME`。目标机上的超时、停止和恢复尚未验证；不是系统 watchdog 或 SMB5 bark 中断 |
| **NFC（SN100T）** | 实验配置接入 I²C1 与 Linux NFC/NCI；读取实体 MIFARE 卡的记录来自参考设备，目标机上的完整 NFC 使用流程尚待验收 |

### ❌ 当前未启用 / 已知限制

| 能力 | 原因 |
|---|---|
| **蜂窝基带（通话 / 短信 / 流量）** | 未启用，**基带分区严禁擦除** |
| **触摸屏** | 当前显示构建未接入触摸驱动 |
| **摄像头 / 指纹 / 红外 / 音频** | 当前未启用 |
| **NFC** | 仅集成在可选实验内核，默认发布配置未启用 |
| **USB Host（外接硬盘 / 键鼠）** | 原生 CSOT 配置使用 Type-C 自动切换 USB 2.0 角色。原生 NCM/ACM 服务随设备控制器启停。外接盘读取和切回 NCM/ACM 仍待真机往返验收。见 [USB 验收步骤](../../../../make-fnnas/qualcomm/sm8250/docs/flash-acceptance.md#usb-host-与设备模式往返)。 |
| **休眠 / 深度待机** | 主动 mask `sleep/suspend` 与关闭 WiFi 省电，保障 NAS/服务器 7×24 在线 |
| **GPU 超频档过热保护** | 基线超频至 800/900 MHz 时无 GPU cooling device 降频保护；NAS 长跑建议保持原厂 587 MHz 或做好散热 |

---

## 二、三个必须知道的“引导硬约束”

1. **DTB 必须带 `__symbols__` 与 `/abl_ovf` 锚点树**
   小米 ABL 会把原厂 `dtbo` 中的 overlay 叠加到 base DTB 上，依赖符号表定位。基础 DTB 内包含 **152 个 `/abl_ovf` 占位锚点**（按原厂 dtbo fixups 列表生成）。缺失会导致 **设备秒进 fastboot**，无法进入内核。当前构建链通过 `verify-dtb.py` / `check-installed-dtbo.py` 校验。
2. **内核 Image 中的 `qcom,kona` 等长补丁**
   ABL 会将根节点 compatible 覆写为 `qcom,kona*`，而内核 `ubwc_config.c` 原表仅登记了 `qcom,sm8250`，会导致匹配失败（`EINVAL`）进而影响 mdss / GPU 初始化。基线通过在内核中将 `"qcom,sm8250"` 等长替换为 `"qcom,kona"`（或直接在源码修改 `ubwc_config.c`）来解决，这也是后续切到 `6.18.60` 源码编译时必须保留的修复。
3. **`dtbo` 策略按流程区分**
   ABL 需要可叠加的 overlay。**历史 Debian** 与 stock-DTBO 调试档必须使用原厂 `dtbo.img`；**当前原生完整包**使用随包、已按官方摘要与本次 DTB 校验过的 DTBO，按 `FLASH.md` 写入。本仓库不内嵌厂商专有二进制。

---

## 三、⚠️ 安全与禁忌（刷机前必读）

### 绝对不要擦除的分区

原生完整包在获授权后写入 `dtbo`、`userdata`、`boot`；历史 Debian 通常写 `boot`/`userdata` 并刷回原厂 `dtbo`。以下分区一旦擦除，**基带 / IMEI / WiFi 出厂 MAC 会永久丢失且无法恢复**：

```text
modemst1  modemst2  fsg  fsc  persist  mdm1m9kefs1  mdm1m9kefs2  mdm1m9kefs3
```

- 刷机工具请使用 **MiFlash2020 自带的新版 fastboot**（避免旧版 fastboot 的 sparse 截断问题）。
- **不要读取 `/sys/bus/nvmem/devices/qfprom0/nvmem`（efuse）** 或其他已断电外设的 MMIO，否则可能触发异步 SError 导致 Kernel panic。

---

## 四、目录结构与构建链

```text
fnnas/
├── .github/actions/prepare-fnos-base/action.yml
├── .github/workflows/{build-fnos.yml,build-kernel.yml,ci.yml}
├── make-fnnas/
│   ├── boards/xiaomi-umi.yml
│   ├── fnnas-files/
│   │   ├── platform-files/qualcomm/sm8250/
│   │   └── different-files/xiaomi-umi/
│   └── qualcomm/sm8250/
│       ├── kernel/{config,patches/sm8250-6.18,dts,packaging}/
│       ├── boot/abl-android-v2/{baseline,overlays,tools,tests}/
│       ├── scripts/
│       └── sources/fnos-arm64.lock
├── renas
├── rekernel
├── refnos
├── rekernel-umi
├── docs/
├── out/
├── LICENSE
├── NOTICE.md
└── docs/qualcomm/sm8250/xiaomi-umi/README.md
```

[原生 fnOS 构建目录与审计说明](../../../../make-fnnas/qualcomm/sm8250/README.md)记录了底包来源、层级及组装边界。
用 `./renas -b xiaomi-umi --help` 查看镜像操作，用 `./rekernel -b xiaomi-umi query` 查询可编译的 Linux 源码版本。

---

## 五、文档索引

| 文档 | 内容 |
|---|---|
| [`getting-started.md`](./getting-started.md) | 当前原生 fnOS 安装入口与首启 |
| [`operations.md`](./operations.md) | USB、WebUI、日志与日常运维 |
| [`troubleshooting.md`](./troubleshooting.md) | 用户向故障排查 |
| [`build.md`](./build.md) | 内核选版、底包审计与镜像组装 |
| [`release.md`](./release.md) | 产物状态、提升、校验与发布 |
| [`ram-probe.md`](./ram-probe.md) | 保留 Android 的 Fastboot RAM 探针 |
| [`ram-recovery.md`](./ram-recovery.md) | 独立 RAM Recovery（开发预览） |
| [`native-ota.md`](./native-ota.md) | 原生 OTA 方案与证据边界 |
| [`legacy-debian.md`](./legacy-debian.md) | 已退役的独立 Debian 适配说明（外链） |
| [`CONTRIBUTING.md`](./CONTRIBUTING.md) | 本地检查、PR 拆分与许可边界 |
| [`RELEASE-NOTES.md`](./RELEASE-NOTES.md) | GitHub Release 正文模板 |
| [`evidence/btrfs-p0/`](./evidence/btrfs-p0/README.md) | Btrfs P0 RAM 验收证据 |
| [`NOTICE.md`](../../../../NOTICE.md) | 版权声明与源码出处 |

实现侧验收与布局说明：[`flash-acceptance.md`](../../../../make-fnnas/qualcomm/sm8250/docs/flash-acceptance.md) · [`known-issues.md`](../../../../make-fnnas/qualcomm/sm8250/docs/known-issues.md) · [`umi-storage-layout.md`](../../../../make-fnnas/qualcomm/sm8250/docs/umi-storage-layout.md)

---

## 六、下载说明

发布状态见 [release.md](./release.md)。大体积镜像不进 Git，使用 [FnNAS Fork Releases](https://github.com/Ben8368/fnnas/releases)。独立 Debian 适配已退役，历史成品仅见 [外链说明](./legacy-debian.md)。
