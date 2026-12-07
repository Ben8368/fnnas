# Umi BootShim 入口探针：主机及真机记录（2026-12-04）

**主机验证。** 本节只验证了解包后的入口代码，不验证 ABL 交接、EDK2、GOP、fnOS 或 OTA。没有 Linux 内核构建或内核包，也未运行 CI。

- 工作区基于 `5b386220bf25f5a0566fa351bc0933cb168087f7`，含本次未提交改动。`build.log` 记录实际构建脚本、补丁和打包器的 SHA-256。
- 上游 Git 对象来自 `48bc41218c480519bfd299c22205f44e418df9d0`，Profile 为 `umi-entry-reset (3s/9s)`。固件、DTB、FAT 与[上轮真机对照](../uefi-wrapper-20261204/README.md)相同。两个探针均保留原 304 字节 shim 长度及完整 64 字节头；仅替换入口后的指令与填充。封装工具重新核对已获 ABL 应答的对照镜像 SHA-256 和解包组件。
- 两个成品分别在 QEMU 8.2.2 `virt` 上解包，从第一条指令开始执行；QMP 记录从 `RESUME` 至 `SHUTDOWN / guest-reset` 的时间，不把宿主超时当成复位。

| 探针 | 镜像 SHA-256 | QEMU 实测 |
| --- | --- | ---: |
| 3 秒 | `760f99f744c3a8b777e92cdfb1ecc54995de3690525072c70575ff487e6eb5a1` | 3.000 s |
| 9 秒 | `b840cdd64800d1c65dcc1d31813c5d6fccfa0a5855b21fda3d8fe9b959449122` | 9.000 s |

本地外部归档：`D:\fnnas-evidence-archive\uefi-entry-probes-20261204`。构建、封装审计、反汇编和产物摘要见 `SHA256SUMS`；`qemu.log` 摘要为 `022625ab12dea84d9898b973d6464af36dc912c7b06e1a0f92a7892b1e31994b`。

**为什么不依赖 pstore：** 原版 shim 向固定地址 `0xb0000000` 写 `UMI0/UMI1`。原 fnOS 恢复内核日志确实显示该范围是 ramoops，但本次封装使用的 CSOT DTB 中没有 `compatible = "ramoops"` 的节点。两者不是同一份运行时内存图，ABL 的修订和重启后的保留情况均未知。这不是原版 shim 未执行的证明。新探针不写这个区域，不应期待它产生 `UMI0/UMI1`。

## 真机：仅 3 秒探针（13:24，Asia/Shanghai）

预检确认单台 `product=umi`、`unlocked=yes`、`is-userspace=no`，3 秒成品摘要与上表相同。仅执行一次定向 `fastboot boot`，没有刷写、重试或发送宿主重启命令。

- 下发和 `Booting` 均返回 `OKAY`。从发起命令起的最初两次 `fastboot devices` 采样未列出目标（采样与传输并发）；+0.689 s 已重新列出。不能把这段未列出等同于物理 USB 断开或定时复位。
- 共采样 136 次；从 +0.689 s 至命令结束后约 25 s 的后续样本均列出目标，包括预期的 3 s 窗口。末尾只读 `getvar` 仍得到 `product=umi`、`is-userspace=no`。
- 未观察到可归因于探针的 3 s 重启；无法判定是 ABL 未交接，还是入口后的计时或 PSCI 路径未完成。无屏幕、串口或本轮 fnOS 恢复证据。按停止条件未下发 9 秒探针。

原始归档：`D:\fnnas-evidence-archive\uefi-entry-fastboot-3s-20261204-132413`；采样为 Fastboot 工具枚举，而非 USB 总线跟踪。

```text
58b183086ae20c63b34f14b19c6b2affd5b5675c5fe0482d06259eb24593e8b3  attempt.log
5b78c601f5e012bb72c328cb0d599ccbc85a5fc37e641298f301b2dd87448890  samples.tsv
```

## Linux 阳性对照与 `text_offset` 单变量实验

2026-12-04 13:28，上一轮遗留的 Fastboot 会话对历史 Linux RAM 阳性镜像返回非零，首次捕获程序没有保存 stderr，不能确定错误原因。同一台手机执行 `fastboot reboot bootloader` 后重新核验 Umi、已解锁、非 userspace Fastboot，随后临时启动**完全相同**的镜像。后续对照应从独立的 bootloader 会话开始；一次前后对比不能证明会话状态是唯一原因。

- 阳性 RAM 镜像 SHA-256：`85bbbf827291d5917326ecf43f9b8dea5a8594a5ce3b2ef43c23844bc96b10c9`，复用历史原物而非新构建。FnNAS `fcaf2200cf3bb93b53bf19b7648796734e1c8ad0`；Linux `4700e3adf3b24b39dd4929e9c6d62811ba3ccea8`；CSOT 90 Hz；包摘要 `5971a185589196093eb6894a936f4ddf91ce5cafcf2d55023b52130a3fbce54f`；原 Run `45776441465` / Attempt `1`。
- 13:29:47 ABL `Booting OKAY`，+6.225 s 已不在 Fastboot，+18.259 s 枚举 COM7；串口实际报告 `UMI_PROBE: PID1 kernel=6.18.65-csot90-sm8250` 以及预期包摘要。+51.304 s 探针 ACM 消失。原 fnOS 后来通过 USB NCM 返回 HTTP 200、标题 `飞牛 fnOS`。本轮不刷分区，不代表经过 EDK2 启动，也未测试 OTA。
- 原始证据：`D:\fnnas-evidence-archive\uefi-control-clean-20261204-132941`。串口日志 SHA-256 `b5ea08f653bbc01110af9bbb43ff9ca221923f6bc484ef35ffb703bd929a0a19`，另有 `host.log`、`recovery.txt` 及 `SHA256SUMS`。

对照镜像与原 3 秒探针都使用 Android v2/4096、相同的 kernel/ramdisk/tags/DTB 头地址和 gzip 内核段，但解压后 ARM64 Image 头中的 `text_offset` 分别是 `0` 和 `0x9fc00000`。两种镜像还有其他差异，不能从比较本身判定根因。

据此生成 `Mu-umiLinux-offset0-reset-3s-v2-4096-abl-addresses.img`（SHA-256 `d21e8b263b0acb630b7546f6de511ad04de29b153f95f298d3224d0f4857a389`）。与**原 3 秒探针**逐字节对比，解压后仅下标 10、11 不同；完整 64 位偏移字段由 `0x9fc00000` 变为 `0`，入口指令、FD、DTB、FAT 和其他 ARM64 头字段不变。两者 ramdisk 起点均为 376832，该位置至镜像末尾完全相同。封装审计通过，QEMU 记录 `guest-reset` 3.003 s；该机器模型跳过 ABL，不能验证新偏移对手机的效果。主机归档 `D:\fnnas-evidence-archive\uefi-offset0-20261204`。

### `text_offset` 真机配对结果（13:47–13:48）

分别重新进入 ABL，Windows PnP 两次均观察到原 Fastboot 设备消失并在约 4.4 s 后重新出现；之后逐项确认目标 Umi、已解锁、非 fastbootd。两轮都仅临时下发，不写分区。

| ARM64 `text_offset` | Booting | 下发后约 23 s 的 Windows PnP 采样 | 最终只读查询 |
| --- | --- | --- | --- |
| 原版 `0x9fc00000` | OKAY | 251/251 次可见 Fastboot | ABL 应答 |
| 对照 `0` | OKAY | 251/251 次可见 Fastboot | ABL 应答 |

在原设备树和这个实验条件下，单改偏移不足以产生预期重启；这并不证明 ABL 忽略偏移。此前下发期间 `fastboot devices` 短暂不列出目标，并未在本次 PnP 观察中复现为设备移除。外部归档 `D:\fnnas-evidence-archive\uefi-offset-pair-20261204-134745`，`host.log` SHA-256 `a09d2807464c1ad6140cfe02fc320db56a74f5760300d9e44896fb11a7a7eed9`。

### 设备树单变量实验

历史设备日志报告 `androidboot.dtbo_idx=11`。在保存的 DTBO 表（`47cd75d0f1564355ef85b24ba4b1d1ecfeac3e7a6b11be480685d46c4b9cf4b9`）上，UEFI 封装的 DTB 缺少第 11 项需要的 153 个符号。阳性 Linux RAM 镜像内的 CSOT DTB（`ebce30e2eb15bb777602c41bc25a44ecc455b34b6453cb582e4b69c18d7ad2f4`）通过全部 12 项 `--protect-live` 预检。本轮没有读取或改写设备的 DTBO 分区；这是对归档字节的验证。

`package-dtb-control.py` 从摘要锁定的 Linux 阳性镜像直接抽出该 DTB，替换原探针里的独立 v2 DTB 段，只更新相应长度、镜像 ID 与填充。不重新压缩 kernel，不改 FAT，不改入口偏移 `0x9fc00000`。3 秒成品 SHA-256 `5c7d845c01790fac6d55429679231891a948d2505bd13a1455422709b649cd38`，9 秒成品 SHA-256 `296b049cbc9ceaf0e9aa3839eaa45b382fe598fdbdcdd153bc8578b58fcd99fd`。构建和预检归档：`D:\fnnas-evidence-archive\uefi-dtb-control-20261204`。

### 替换 DTB 后的真机结果（13:54–13:58）

每次核对镜像 SHA-256、重新进入 bootloader、观察到一次完整的 USB 消失/再枚举，再核验设备。下表时间均相对主机发出 `fastboot boot`，是 Windows PnP 的首次观测值，不是 CPU 入口或 PSCI 的时间戳。两轮都 `Booting OKAY`。

| 探针 | Fastboot 首次消失 | fnOS USB 首次出现 | 末态 |
| --- | ---: | ---: | --- |
| Linux 对照 DTB，3 s | +1.689 s | +35.431 s | `UMI-JOURNAL`、fnOS WebUI HTTP 200 |
| Linux 对照 DTB，9 s | +1.680 s | +36.630 s | `UMI-JOURNAL`、fnOS WebUI HTTP 200 |

**能复现的是设备树影响了 ABL 之后可观察到的行为**：保持原 3 s 探针的压缩内核、FD、FAT 和偏移不变，只换设备树，即由持续停在 Fastboot 变为离开并恢复原系统。**未证实的是探针主动复位**：配置相差 6 s，但两次 fnOS USB 返回时间只差 1.199 s；两轮离开 Fastboot 的时刻也基本相同。不能用 USB 消失证明执行到 BootShim、SEC 或 DXE。这两份探针本来就不跳转到 FD，也不会写 `UMI0/UMI1`。没有刷写，无经 UEFI 的 Linux/fnOS 或 OTA 结果。

- 3 s 归档 `D:\fnnas-evidence-archive\uefi-linuxdtb-device-20261204-135414`，`host.log` SHA-256 `241df66f00713b64554a0c700481a3fa073ac7343f4121e236ce1fbf96d876d8`。
- 9 s 归档 `D:\fnnas-evidence-archive\uefi-linuxdtb-9s-device-20261204-135706`，`host.log` SHA-256 `8f452f88e9a7630fc6c9f3d37b71dc4b21343b5c4613b768c424c3a9979ca6f6`。
- 已另外用 `package-dtb-control.py --firmware` 对旧全固件对照镜像做相同的 DTB 替换，生成 `Mu-umiLinux-linuxdtb-full-v2-4096.img`，SHA-256 `4158ffe0278cc79648b55ebdd349fd850dcb25420cd4c08b1067ff7a69786699`。机外字节校验通过，真机记录见下节。归档 `D:\fnnas-evidence-archive\uefi-linuxdtb-firmware-20261204`。下一轮应取本次启动的新鲜 `UMI0`、`UMI1`、SEC/DXE 日志或可归属的屏幕输出，不以重启时长判定 UEFI 成功。

### 完整 FD 真机到达 Boot Manager（14:16、14:18，Asia/Shanghai）

两次临时启动同一 SHA-256 `4158ffe0278cc79648b55ebdd349fd850dcb25420cd4c08b1067ff7a69786699`。第二次下发后 +1.685 s Fastboot 消失，+48.539 s 出现 fnOS USB，恢复后 USB NCM 返回 HTTP 200、标题 `飞牛 fnOS`。恢复入口不能证明 Linux 经 UEFI 引导。没有刷写或更新 OTA。

用户在重放时提供两张手机屏幕原图：先显示 `Project Silicium`，再显示 `Failed to Find an Operating System!`。锁定源码中的 `Silicon/Silicium/SiliciumPkg/Library/BootManagerLib/BootManager.c` 的 `PlatformBootManagerUnableToBoot()` 调用 `DisplayBootGraphic(BG_NO_BOOT_OS)`，等待 10 秒并请求 `EfiResetShutdown`。这是本机执行到 EDK2 启动管理器且 CSOT 显示可用的物理证据。没有本轮 `UMI0`、`UMI1` 或串口阶段日志；COM11 枚举后无法打开。照片不能证明按键、UFS、Linux EFI Stub 或 fnOS/OTA 的 UEFI 路径已通过。

本地原始归档 `D:\fnnas-evidence-archive\uefi-linuxdtb-full-replay-20261204-141838`。照片未上传；对应摘要为：

| 文件 | SHA-256 |
| --- | --- |
| `silicium-splash.jpg` | `12da5e15ca16437d61f9e69cbf6039007cf0ca8d78aa1761c715b854f6e4556d` |
| `silicium-no-os.jpg` | `ba34a8252e1f30a67183a07b3fd8dbf0bfe88541fe55b038893fde7b073e2516` |
| `host.log` | `1c3b1010390e8089cd38156dd0a3633ba5baaf87640995051a52ed07d0f0c207` |

该次 UMIDIAG FAT 仅放置 `README.TXT`；诊断应用编进 FV 并不自动建立启动项。下一轮候选使用同次完整 FD 和同一 DTB，在 RAM FAT 加入 `EFI/BOOT/BOOTAA64.EFI`（`LinuxMemoryMapDiag`，应用摘要 `31f6616e6008cf593939fc5c2a013fbd1e20a607039358ae7ebd46fa777ba964`）。已读回逐字节验证 EFI 文件、确认 AArch64 EFI application、校验 FAT 文件系统，并确认仅 RAM FAT 与 Android image ID 改动。镜像 SHA-256 `dd4aebb145caf09a5d0a3fd921180d62763fc0c1f2466a31517bbc117934856d`，本地 `D:\fnnas-evidence-archive\uefi-ramdiag-20261204`。尚未真机验证该卷能被 BDS 枚举并启动应用。


### RAM FAT EFI memory-map application executed (14:31, Asia/Shanghai)

On 2026-12-04 at 14:31, the exact previously audited RAM-diagnostic image (`dd4aebb145caf09a5d0a3fd921180d62763fc0c1f2466a31517bbc117934856d`) was temporarily booted after a fresh bootloader re-entry. Preflight again reported `product=umi`, `unlocked=yes`, `is-userspace=no`; Fastboot returned `Booting OKAY`. Windows PnP first observed Fastboot absent at +1.687 s. It remained absent through 666 samples in the 68-second observation. This is a host-side USB enumeration result, not proof of which firmware stage ran after the handoff. No partition was written.

The two original handset photos show `UEFI_MEMORY_MAP version=1 descriptor_size=48 bytes=3024`, descriptor indices 000–062 (63 descriptors), and `Map captured before Linux handoff. Press any key to return.` This establishes application execution and a successful `GetMemoryMap()`; the device path is inferred from the FAT-only control, not directly observed. It does **not** establish that the map is safe for Linux, that a key press was received, or that `ExitBootServices()`, Linux EFI Stub, Linux, fnOS, or OTA succeeded. The displayed map remains the inherited firmware map; it has not been audited against this handset's live FDT/SMEM and all reserved ranges.

This closes the earlier boot-option discovery uncertainty: the diagnostic app was compiled into the FV, but the README-only RAM FAT did not expose it as a BDS path; adding the matching AArch64 application as `\EFI\BOOT\BOOTAA64.EFI` was the controlled FAT change. The exact loaded device path was not printed.

Raw local archive: `D:\fnnas-evidence-archive\uefi-ramdiag-device-20261204-143103`. Evidence files and SHA-256:

| File | SHA-256 |
| --- | --- |
| `ramdiag-screen.jpg` | `4b70e2a83374977e2b63e8fcfbdd23f8dfcbccae6469ddeae121373563e16840` |
| `ramdiag-descriptors.jpg` | `73fa141cc378b6ba3831503468052b873a41dde198c34bb717bdd9e7f3fa0385` |
| `host.log` | `59df1c0b54a83ddbdf714753b32bdbf2831167871741fdb6e92a84fcd3a1fc43` |
| `ramdiag-pnp.tsv` | `255231d96794cb4bb1a33cb4b4ea5d390d91e21152a7ec4d3bc4ed6f088232d5` |
| `run.py` | `d6959ebe945c57634e859df79664a6c0396e9bc3f6ead92c519407f0f6a13a76` |

## Linux EFI Stub：主机预检（未下发）

用本次固件构建清单核对了生成的 `MemoryMapLib.c`（SHA-256 `f2b89bb24e888e21c2b7864470fea2f9351912e629fb12acab1a1defd74833c1`），逐段与同机旧恢复内核的 `post-reboot-console.log.kernel`（SHA-256 `cab8fc8b281e5f40ce7c2b92ba55c1fe096c423392326d690fe25d13bc504473`）对照。旧日志有 13 段 early memory node、22 条带地址的 OF reserved memory 记录，且明确 `efi: UEFI not found`；不能当成本轮 UEFI 的 live FDT。下列区间末端不含在内：

| 固件描述 | 同机旧日志交叉核对 |
| --- | --- |
| DXE Heap `[0x98900000,0x9bc00000)`、低 RAM `[0xc0000000,0xe0000000)`、高 RAM `[0x100000000,0x240000000)` | 三段均被旧日志的 RAM bank 完整覆盖，均不与其中 22 条 OF 保留区相交。这是静态筛查，不是内存测试或 live SMEM 证据。 |
| `IPC SHM` `[0x805d0000,0x805f0000)` | 固件标作 `BsData`，落在旧日志 `memory@80000000` 的 `nomap non-reusable` 区内。 |
| `BOOT INFO` `[0x80700000,0x80800000)` | 同样为 `BsData`，落在旧日志 `xbl-aop@80600000` 的 `nomap non-reusable` 区内。 |
| framebuffer、DFPS 和 ramoops | 固件表均标作 `Reserv`，起止与旧日志的 `cont-splash`、`dfps-data`、`ramoops` 相符。FD 本身是 `BsData` 而非永久保留。 |

**交接条件未满足。** 不能仅凭最高 bank 地址认定 map 合格；尤其不能假定 Linux 回收 Boot Services 内存时还看得到上述两处保留。实测控制镜像的静态 DTB `/memory@80000000/reg` 为 `0 80000000 0 0`（长度为零），不应将它直接作为已有运行时修订的 DTB。已核对 `UmiRamPayloadDxe` 从 entry-argument HOB 找到 ABL FDT，经 `/chosen/linux,initrd-*` 定位的是外层 FAT；该驱动安装的是 Block I/O，并不因此证明 EFI 配置表发布了给 Linux 的 FDT。下一轮先做只读诊断：比对 ABL FDT 与 EFI FDT GUID 表条目，打印 memory/reserved 区间；在两处冲突有可靠的保留策略之前不调用 Linux EFI Stub。也不能把外层 FAT 当作给 Linux 的 initramfs。

**已准备但不可自动启动的 FAT。** 新工具 `stage-linux-efi.py` 只接受前述已验收的 `85bbbf82…` RAM 控制镜像，不重建内核。内核解压后实测为 AArch64 PE32+ EFI application。80 MiB FAT16 中的三个文件均经逐字节读回和 `fsck.fat -n` 检查；没有默认 EFI 启动文件、启动选项或 Android 封装。尺寸低于驱动的 128 MiB 上限，不说明 ABL 实际摆放一定满足 boot window 和不重叠约束。

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| LINUX.EFI | 51403264 | `9b7fee5c5c08ab1b0b7a65cff7a107869f5fd78af74ed8a0218af49c1a95cd76` |
| INITRD.GZ | 12505394 | `3c2b829ff46b7e3a572e466faaa35e966281d59a6dba1f4d60150de6e054f78a` |
| BASE.DTB（只供对照） | 157334 | `ebce30e2eb15bb777602c41bc25a44ecc455b34b6453cb582e4b69c18d7ad2f4` |
| stage.fat（本次产物） | 83886080 | `641f7dc5458f2720067f5477537ef774c704e635a588828a8171af5fea73eb11` |

本地：`D:\fnnas-evidence-archive\uefi-linux-stage-20261204\stage.fat`。复用同一历史 6.18.65 CSOT 90 Hz 包及其探针；未新建内核、未运行 CI、未访问设备分区。后续真机通过条件：不同于直接 ABL 引导，须同时留存 Linux EFI 初始化证据和这次 RAM 交接专属的 USB ACM PID 1 标记；fnOS/OTA 另计。


## ABL 与 EFI 设备树对照探针

新应用 `LinuxFdtDiag.efi` 从 Silicium entry-argument HOB 读取 ABL 的 x0，再独立查找 EFI Device Tree GUID `b1b621d5-f19c-41a5-830b-d9152c69aae0`；报告该 GUID 的条目数，比较首条指针和完整 FDT 字节，不用 CRC32 代替逐字节比较。首屏直接显示两侧对 IPC SHM `[0x805d0000,0x805f0000)`、BOOT INFO `[0x80700000,0x80800000)` 的覆盖结果；按键后可逐页拍摄 RAM、固定保留区和 FDT 头部 reservation block。`no-map`/`static` 表示一个启用的固定、不可复用 `reg` 元组覆盖整段，`partial` 不是完整覆盖；该结果不是 Linux 对内存的实际处理结果。

复核历史内核所用 Linux Stable 提交 `4700e3adf3b24b39dd4929e9c6d62811ba3ccea8` 的 [EFI FDT 源码](https://github.com/gregkh/linux/blob/4700e3adf3b24b39dd4929e9c6d62811ba3ccea8/drivers/firmware/efi/libstub/fdt.c)及其表查找：未传入 `dtb=` 时，EFI Stub 读取匹配 GUID 的第一项；在复制设备树后它会删掉所有 FDT 头部 `/memreserve/` 条目。因此探针只列出这些条目，不把它们算作保护；也不计入动态区、`reusable`、默认 CMA 或停用节点。没有覆盖、只有部分覆盖、EFI 条目缺失/重复/不可读，或与 ABL 字节不一致，都不能放行 Linux EFI 启动；即使两侧一致，仍须解决实机 EFI 内存图的冲突。

构建基线 `9bb9ecaeed7a4452db54dac50953f8a68058b4da` 加本地改动；固件源码仍为 `48bc41218c480519bfd299c22205f44e418df9d0`，`umiLinux DEBUG CLANGPDB AARCH64`。QEMU 首次尝试在应用入口前捕获到 `FAR=0xb0000004` 的读异常；构建报告确认默认 DebugLib 会构造 Umi 的 ramoops 串口。现仅对此应用改用 `BaseDebugLibNull`，不改变底层已验证固件。

最终应用在 QEMU 8.2.2 `virt` 上通过：模拟 EFI 只发布一项有效的 FDT、没有 Silicium HOB，报告 `Comparison: unavailable`，合成固定 `no-map` 完整覆盖 IPC SHM；BOOT INFO 只有 `reusable` 和 `/memreserve/` 区，且另一个完整 `no-map` 节点被停用，因此报告 `BOOT INFO=none`。串口日志还观察到按键后的区间详情。QEMU 没有验证 Umi 的 ABL 指针、真机 EFI 表或实体按键。没有构建 Linux 或内核包，没有跑 CI、访问手机、启动 Linux EFI Stub 或调用 `ExitBootServices()`。上文 80 MiB Linux FAT 未合入。

| 归档产物 | SHA-256 |
| --- | --- |
| `LinuxFdtDiag.efi`（FAT 内 `EFI/BOOT/BOOTAA64.EFI`） | `0abe24f6b94a56da80848ba72c8bc3e6c3dade27ffda2a678acd08d00d8a4ac7` |
| `Mu-umiLinux-linuxdtb-fdt-audit.img` | `141d9f5ef6c1169daa0f037c6e78e89affb0f09b0003f4fd193a0c7ae3792722` |

本地归档 `D:\fnnas-evidence-archive\uefi-fdt-audit-20261204`。`package.log` 独立重算 Android v2 image ID、验证 FAT 和应用回读，并确认基于真机 `dd4aebb1…` 镜像只改 8 MiB RAM FAT 与 Android image ID。真机试验需先获授权并做 bootloader Fastboot 预检，只临时启动该诊断镜像；先拍 `UMI_FDT_AUDIT v1` 首屏，再视实体按键响应拍明细。没有首屏就记为未观察到探针执行，不刷分区，不启动 Linux。

### 真机已下发一次：主机记录（2026-12-04 15:46，Asia/Shanghai）

用户已进入 Fastboot 并授权一次临时启动。预检只枚举到历史同一台设备，报告 `product=umi`、`unlocked=yes`、`is-userspace=no`；现场重算镜像 SHA-256 与上表一致。15:46:53 收到 `Booting OKAY`。相对提交 +1.670 s，Fastboot 从 Windows PnP 消失；35 秒观察中共 380 个样本，结束时未回到 Fastboot。未调用 `flash`、`erase` 或 `reboot`。上述只证明主机传输及 USB 枚举变化；仅凭这段日志不能确认探针执行；真机首屏见下。

本地原始归档 `D:\fnnas-evidence-archive\uefi-fdt-audit-device-20261204-154652`；`host.log` SHA-256 `768f02037d9496f8ad0bdf0f59e95f950c7f477f20c182c2c5001ee0810564b0`，`fdt-audit-pnp.tsv` SHA-256 `e320f1d1c507366e6612a555b6113f4595e315016e45ca31efc5c44bd0fd0e31`；完整清单见该目录 `SHA256SUMS`。

### 真机首屏：ABL 的运行时 FDT 有效，EFI 未发布 FDT

用户提供的首屏照片显示 `UMI_FDT_AUDIT v1`，确认这次 AArch64 EFI 应用在 Umi 上运行，不再只靠 Fastboot 应答推断。原照 `fdt-audit-summary.jpg` SHA-256 `3c3967de738485c6475af8500a3e9915e41e4c8163d710b552e8c20ea95a89be`；外部归档含仅旋转、裁切、放大的审阅副本 `fdt-audit-summary-crop.png`。前摄开孔挡住 x0 地址的一部分，不据此抄录完整地址。

| 首屏 | 可确认的结果 |
| --- | --- |
| `ABL ... header OK`；`ABL bytes=527713 crc32=17A6414F` | 从 entry-argument HOB 读取并解析了运行时 FDT；大小与包装中静态 DTB 不同。CRC32 是探针对完整 `totalsize` 字节的读回摘要，不是导出的原始 DTB。 |
| `ABL RAM tuples=3 IPC SHM=no-map BOOT INFO=no-map` | 每个目标区间均被 ABL FDT 中一个启用、固定且非 `reusable` 的 `no-map` 元组完整覆盖；3 个是探针读取的非零 RAM 元组数，不是 RAM 审计结论。 |
| `EFI FDT GUID ... =0`；`not published`；`Comparison: unavailable` | 这个已启动的 FD 没有为 Linux 的正常 EFI FDT 查找路径发布条目。不是 EFI 和 ABL 两份设备树内容不同，也不是 EFI 已发布一份但校验失败。 |

本轮确认了**运行时树有这两段保留、当前固件没有交给 EFI 应用**。实体键和区间明细页仍待观察。下一个固件诊断门槛是以经校验的 ABL FDT 副本发布唯一 EFI FDT 条目并复核两段保留，同时在 EFI 内存描述符上解决原 `BootServicesData` 冲突。外层 8 MiB FAT 的 `/chosen/linux,initrd-*` 不能作为内核 initramfs。未验证 Linux EFI Stub 或 `ExitBootServices()`；fnOS/OTA 结果不变。

### 自行重启后回到已安装的 fnOS

用户报告拍摄后未按键，设备自行重启。2026-12-04 15:56:32（Asia/Shanghai），主机通过同机 USB NCM 对既有 WebUI 做只读请求，收到 `HTTP 200` 和标题 `飞牛 fnOS`。这是恢复观察时刻，不是重启时刻；未捕捉到复位原因。探针没有主动请求复位，但锁定 Mu Basecore 的 `BmBoot.c` 在 `StartImage()` 前设有 300 秒 UEFI watchdog，等待按键时超时是可能原因，尚未证实。本轮没有验证由 UEFI EFI Stub 引导 fnOS，也没有验证物理按键或明细页。

归档 `recovery-host.log` SHA-256 `c8badecad191a3518b8e5c456dcfd90372846e623b3c310a00e2531e9060a772`。

归档 `recovery-web.html` SHA-256 `a003a62ee586e9714ee5de6c31a9b4da283d6f3ccb5f397e539f03aad95fa992`。

## FDT 对照探针逆时针横屏版

FDT 探针在 1080×2340 的 GOP 上用 HII 系统字体绘制文字，以 `(x,y) → (y,2339−x)` 将逻辑 2340×1080 画布逆时针旋转 90°。每页重绘，明细续页重印区间标题。图形输出出错时回退到 EFI 文本控制台。此实现只覆盖 FDT 探针界面，UEFI 启动标志和菜单旋转待单独实现。

QEMU 8.2.2 的串口烟测复核了文本回退和 FDT 结果。另用 `virtio-gpu-pci,xres=1080,yres=2340` 驱动 EFI GOP 和 HII 字体，截取首屏和两页明细。原始截图为 1080×2340，审阅副本按手机横拿方向旋转至 2340×1080。检查了文字边界、清屏和重复标题。QEMU 通过虚拟串口注入按键。CSOT 面板的显示方向、前摄开孔附近的文字位置和实体按键仍待真机观测。

构建沿用 FnNAS 基线 `9bb9ecaeed7a4452db54dac50953f8a68058b4da` 加本地源码，Mu 源码为 `48bc41218c480519bfd299c22205f44e418df9d0`，配置为 `umiLinux DEBUG CLANGPDB AARCH64`。从实测 `dd4aebb1…` 诊断镜像封装，独立重算 Android v2 ID，并验证除了 8 MiB RAM FAT 和该 ID 外，其余字节与基准一致。通过 FAT 完整性和 EFI 文件回读检查。

| 归档产物 | SHA-256 |
| --- | --- |
| `LinuxFdtDiag.efi` | `bd56dd4a8b0304b64bb2afb93501d78f1452fe5dce6b5d50d0a2e4b717cd4606` |
| `Mu-umiLinux-linuxdtb-fdt-landscape.img` | `182742b24e298e2805e59c22d4c20b02f5ff0b8d6ace5d53b78afd285cdc2a78` |

外部归档为 `D:\fnnas-evidence-archive\uefi-fdt-landscape-20261204`，内含源码快照、构建与封装日志、QEMU 截图和摘要。本轮没有启动或重启手机。

### 横屏版真机临时启动的主机记录（2026-12-04 16:19，Asia/Shanghai）

校验镜像 SHA-256 后，预检确认仅连接一台 Umi，`product=umi`、`unlocked=yes`、`is-userspace=no`。一次定向 `fastboot boot` 于 16:19:31 返回 `Booting OKAY`。发起后约 1.594 秒，Windows PnP 首次观测到该 Fastboot 设备消失。约 35 秒内共采集 372 个样本，结束时未枚举到 Fastboot。操作只涉及临时启动。真机横屏、前摄开孔附近的文字和实体键翻页需以屏幕观察确认。

原始归档 `D:\fnnas-evidence-archive\uefi-fdt-landscape-device-20261204-161930`。`host.log` SHA-256 `7a527fcb8ab93122637cb806de687ec0bc108aaf741bd8e61d3ecbf7b780861a`，`fdt-landscape-pnp.tsv` SHA-256 `f647a1d3598120a087d69c9edd45dd371534a45a2c501b816c55ceb40af0b22c`。

### 横屏版真机照片

用户补充的图 1–4 依次是首屏摘要和三页 `ABL ranges [start,end)`。图 2–3 底部为 `Press any key for more ranges.`，图 4 为 `End of read-only audit. Press any key to return.`。用户确认在探针内音量上、下的效果相同，均向前翻页；实测在末页按音量上后出现先前照片中的 `Please select boot device` 菜单。这仅描述探针的按任意键逻辑，不代表启动菜单中的按键行为。手机横放且 USB 口在左时，探针文字方向正常，右上角前摄开孔避开了正文。三页明细均重印标题，先前拍到的固件菜单仍以手机的竖屏方向绘制。

本次首屏报告 ABL FDT 为 `527685` 字节、CRC32 `49C89CDB`，并记录 3 条 RAM 元组。IPC SHM 与 BOOT INFO 均报告 `no-map`，明细页可见对应的 `memory@80000000` 与 `xbl-aop@80600000`。EFI FDT GUID 条目仍为 `0`。与 15:46 那次的 `527713` 字节、CRC32 `17A6414F` 相比，两次运行时 FDT 的大小和摘要不同，变化字段尚未定位。

原图与审阅裁图位于同一外部归档。`landscape-summary.jpg`、`landscape-ranges-1.jpg`、`landscape-ranges-2.jpg`、`boot-menu.jpg` 为原图。`sequence-01-summary.jpg` 至 `sequence-04-ranges-3.jpg` 为补拍的连续页面。`*-crop.png` 为审阅副本，菜单副本额外旋转 180° 以便阅读。全部文件的 SHA-256 均已记入 `SHA256SUMS`。

## UEFI Logo 与启动菜单横屏（真机已确认）

`umiLinux DEBUG CLANGPDB AARCH64` 从 UEFI `48bc41218c480519bfd299c22205f44e418df9d0` 与 Mu Basecore `cfb93724a06ff86ff5ba971413368a7809ee42a5` 构建；FnNAS 基线 `9bb9ecaeed7a4452db54dac50953f8a68058b4da` 加本地未提交改动。候选沿用旧真机镜像的 BootShim、静态 CSOT DTB（`ebce30e2…`）和含横屏探针的 8 MiB RAM FAT，只替换解压后的 UEFI FD 并重新封装核验 Android v2 ID。构建脚本默认镜像的 DTB（`7a053c85…`）未使用。未构建新 Linux 内核。

主机解开候选 FD 的 LZMA 固件卷，核实其中是 Umi 私有 GraphicsConsoleDxe（没有原驱动）、两张 BMP 资源均逐像素等于原版逆时针旋转 90° 的结果；GOP 转接层通过 ASan/UBSan 夹具测试，不修改公开 GOP 或按键映射。UEFI 接管之前 ABL 显示的厂商 Logo 不在修改范围。

归档 `D:\fnnas-evidence-archive\uefi-landscape-ui-20261204`，`Mu-umiLinux-landscape-ui-fdt.img` 的 SHA-256 为 `6727cae1f9a4b6490cd01d41f96c9ca071d8adf3121e538d0c2ab6cdda8df532`。本节两次启动均为 RAM 临时启动，不刷写，不由此放行 Linux EFI 交接。

### 新版横屏 UI 单次临时启动（2026-12-04 17:06，Asia/Shanghai）

用户确认后，主机核验镜像 SHA-256，只枚举到目标 Umi，`product=umi`、`unlocked=yes`、`is-userspace=no`。单次 `fastboot boot` 于 17:06:02 返回 `Booting OKAY`。发起后约 1.670 秒 Fastboot USB 枚举消失，随后约 35 秒内未重新枚举到 Fastboot（380 个 PnP 样本）。未调用 `flash`、`erase` 或 `reboot`，未重试。这个结果只证明 ABL 接受临时启动及 USB 状态变化，不能证明 UEFI Logo、探针或菜单已正常显示。

主机日志与原始 PnP 采样归档 `D:\fnnas-evidence-archive\uefi-landscape-ui-device-20261204-170602`；`SHA256SUMS` 已回读全数 3 项。旧版探针图 1–4 不作为该候选的屏幕证据。

### 复测与真机照片（2026-12-04 17:11，Asia/Shanghai）

用户因第一次没留意屏幕，请求用同一镜像再次临时启动。设备已重新枚举到 bootloader Fastboot；再次核对候选 SHA-256、目标 Umi 与解锁状态后，只发起一次 `fastboot boot`。17:11:57 返回 `Booting OKAY`；发起后约 1.675 秒 Fastboot USB 枚举消失，约 35 秒内未重新枚举到 Fastboot（380 个 PnP 样本）。没有刷写或再次重试。

用户确认横屏。照片 1 显示 `Project Silicium` 的 UEFI Logo，照片 2 显示 `Please select boot device` 菜单。两张文字均在同一横屏方向正立，与此前探针的逆时针 90° 方向一致。此次两张照片不覆盖 ABL 厂商 Logo、`NoBootOS.bmp` 提示、菜单上下键导航，也没有重拍新版探针四页。旧版探针四页横屏有独立真机证据，不用本次照片替代。

本地归档 `D:\fnnas-evidence-archive\uefi-landscape-ui-device-20261204-171157`。原样保存 `uefi-logo-landscape.jpg` 与 `uefi-boot-menu-landscape.jpg`，包括照片与启动日志在内的 `SHA256SUMS` 已回读全数 5 项。
