# FnNAS 构建指南 · 小米 10（Umi）

本文适用于 `codex/qualcomm-sm8250` 上的 `xiaomi-umi`。命令均从仓库根目录执行。其他平台见 [FnNAS 本地化打包](../../../../README.cn.md#本地化打包)。

## 本地构建、可选 CI

本地构建和 CI 都是可选产物来源；正式验收与发布必须绑定同一组来源记录。

- `main` 只与 `upstream/main` 快进同步，不承载 Umi 开发工作流。开发位于 `codex/qualcomm-sm8250` 或干净的 `pr/qualcomm-*` 分支。
- 每次构建先从 Linux Stable 解析最高正式 `6.18.y`，编译和回归使用同一 Linux commit。`locked`（当前为 `6.18.60`）和具体版本仅用于复现。
- 补丁必须零 fuzz，或由反向应用证明已经存在。跳过项必须匹配补丁名称和摘要并记录理由；未知冲突立即停止。
- 每个产物记录源码完整 SHA、Linux SHA、profile、包 SHA-256 和构建/审计日志。使用 CI 时另记录 Run ID、Attempt、工作流路径和实际结果；不得用本地测试推断 CI 成功。
- `Build Umi kernel` 默认 profile 为 `csot-90`。对同一源码重跑 CI 时使用 `gh run rerun RUN_ID -R Ben8368/fnnas`，并记录新的 Attempt。

## 原生 fnOS 真机验收

推荐本地编译后用 `native-local-debug` 组装。也可使用 `Build Umi kernel` 的候选包，随后执行 `native-debug` 或 `native-acceptance`。构建和 CI 不写设备。

当前真机记录已覆盖完整包刷写、WebUI 和存储；以 [`flash-acceptance.md`](../../../../make-fnnas/qualcomm/sm8250/docs/flash-acceptance.md) 与 [`umi-storage-layout.md`](../../../../make-fnnas/qualcomm/sm8250/docs/umi-storage-layout.md) 的实际范围为准。OTA 仅观察到 `1.1.31 → 1.2.1202` 混合包安装后继续启动 Umi 内核，不外推为任意版本受支持。

完整输出包含 `boot.img`、`rootfs.img`、`dtbo.img`、`lineage-dtbo.json`、`SHA256SUMS` 和 `FLASH.md`。获得明确授权后，按随包文档执行 `dtbo → userdata → boot`，不要求 RAM 探针。保留 Android 时改用 [RAM 探针](./ram-probe.md)。

若使用 CI 清单：

```bash
./renas -b xiaomi-umi native-acceptance /path/to/fnos-acceptance.tsv
```

输出默认位于 `out/umi-fnos-<profile>-<run>-<attempt>/`。安装、摘要校验、sparse 转换和验收均以随包 `FLASH.md` 为准。

## Umi 内核入口

```bash
./rekernel -b xiaomi-umi query auto
./rekernel -b xiaomi-umi query locked
UMI_KERNEL_VERSION=locked ./rekernel -b xiaomi-umi "$DONOR_BOOT" "$KERNEL_WORK"
```

`auto` 解析最高正式 `6.18.y`；`renas` 可从发布仓库选择相同刷新率的已提升内核：

```bash
./renas -b xiaomi-umi -k 6.18.y -a true kernel query --refresh 90
```

本地编译可复用 CI 构建脚本，但不依赖 Actions：

```bash
UMI_KERNEL_VERSION=auto PACKAGE_UMI_KERNEL=true \
  bash make-fnnas/qualcomm/sm8250/scripts/ci-build.sh csot-90 "$NEW_KERNEL_WORK"
```

从 `$NEW_KERNEL_WORK/evidence/` 读取 `project.sha`、`kernel-source.tsv`、包文件和摘要，不要手工猜测来源字段。

## 官方底包和原生镜像

原生镜像使用已核验的官方 fnOS ARM64 底包、校验过的 Umi ABL donor 和用户有权取得的固件。`sources/fnos-upstream.lock` 固定已真实下载和核验的 `rockchip_1253`；仅有待核验 URL 的锁文件不能作为构建输入。

安装依赖：

```bash
sudo apt-get update
sudo apt-get install -y python3-guestfs libguestfs-tools btrfs-progs rsync \
  mkbootimg cpio kmod initramfs-tools-core uuid-runtime
```

构建机还需可用的 libguestfs appliance 内核。工作目录使用原生 Linux 文件系统，不要放在 WSL 的 `/mnt/c`、`/mnt/d` 等挂载点。

下载、只读审计并组装：

```bash
bash renas -b xiaomi-umi download /path/to/fnos.img.xz

sudo env FNOS_PYTHON=/usr/bin/python3 \
  LIBGUESTFS_BACKEND=direct LIBGUESTFS_BACKEND_SETTINGS=force_tcg \
  bash renas -b xiaomi-umi inspect /path/to/fnos.img.xz --sha256 locked \
    --output /path/to/audit --rootfs-archive /path/to/rootfs.tar

sudo bash renas -b xiaomi-umi -k 6.18.y -a true native \
  /path/to/fnos.img.xz /path/to/umi-boot-donor.img \
  /path/to/firmware.tar "$FIRMWARE_SHA256" /path/to/new-output --refresh 90

(cd /path/to/new-output && sha256sum -c SHA256SUMS)
```

`native` 只消耗已提升的内核；没有符合版本和 profile 的 Release 时停止。输出目录必须不存在。`build` 是面向手工目录的低层入口，不等于官方底包审计。

固件归档只允许包含用户有权取得的 `qcom/`、`ath11k/` 常规文件和明确允许的 QCA6390 蓝牙固件。最低要求包括：

```text
qcom/sm8250/a650_zap.mbn
qcom/a650_gmu.bin
qcom/a650_sqe.fw
qcom/sm8250/xiaomi/elish/venus.mbn
qca/htbtfw20.tlv
qca/htnv20.bin
```

构建记录固件归档和逐文件摘要。不复制 donor `/boot`，也不套用 U-Boot 或通用分区扩容逻辑。新镜像保持已审计的 Btrfs 顶层 ID 5 布局，并将同一根 UUID 写入 ABL 命令行、initramfs 和 fstab。

本地编译和镜像组装可串联：

```bash
sudo bash renas -b xiaomi-umi native-local-debug \
  "$FNOS_BASE" "$DONOR_BOOT" "$FIRMWARE_TAR" "$FIRMWARE_SHA256" "$NEW_OUTPUT" \
  --local-package "$PACKAGE" --source "$FULL_SHA" --linux-commit "$LINUX_SHA" \
  --profile csot-90 --package-sha256 "$PACKAGE_SHA256"
```

CI 来源使用：

```bash
sudo bash renas -b xiaomi-umi native-debug \
  "$FNOS_BASE" "$DONOR_BOOT" "$FIRMWARE_TAR" "$FIRMWARE_SHA256" "$NEW_OUTPUT" \
  "$STOCK_DTBO" "$DTBO_INDEX" \
  --source "$FULL_SHA" --profile csot-90 --run-id "$RUN_ID" \
  --run-attempt "$ATTEMPT" --package-sha256 "$PACKAGE_SHA256"
```

两者使用相同的底包审计、DTBO 预检、布局及模块校验；镜像组装与真机安装分开执行。

## USB 首次配置与启动日志

原生镜像默认提供 CDC NCM 和 ACM。NCM 正常时电脑通过 DHCP 取得 `172.16.42.2/24`，首次打开 <http://172.16.42.1:5666> 创建管理员。若 NCM 已识别但 DHCP 失败，只给 USB 网卡临时设置该地址，不设网关或 DNS。

发行镜像的 ACM 串口（115200 8N1）周期输出 `UMI_BOOTLOG/1 BEGIN/END`，不提供 shell。采集：

```bash
python make-fnnas/qualcomm/sm8250/scripts/capture-usb-console.py umi-console.log
```

`native-debug` 和 `native-local-debug` 支持 journal 回放；Windows 可使用：

```powershell
.\make-fnnas\qualcomm\sm8250\scripts\open-usb-console.ps1
```

完整说明见[日常运维](./operations.md)。外发日志前脱敏。

## 历史 Debian

独立 Debian/Armbian 适配已退役。外部历史成品见 [legacy-debian.md](./legacy-debian.md)。

## 发布

内核验收与提升、标签、资产核对和公开流程见[发布与下载](./release.md)。
