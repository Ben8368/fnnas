# Umi CSOT：通过 USB 串口取回 UEFI FDT 审计

这是温重启回放，不是 UEFI 实时 CDC。记录器在第一个按键等待之前生成摘要和全部区间；当 EFI 树和 ABL 树逐字节相等时，只列一次区间并注明相同。保留原有屏幕翻页。只有运行时 Umi 设备树中的 ramoops 布局与读取器一致、EFI 内存图保留了整个窗口时，才调用已锁定的板级库追加日志。最多记录 64 KiB；越界或中断不产生可验收的完整报告，不写 pmsg 或分区。

## 真机流程（两次 `fastboot boot`，不要 `flash`）

1. 用数据线连接手机。在 Windows 打开第一个 PowerShell，先运行下面的采集器。选用新的日志文件名，保留原始字节及 `.events`。不需要指定 COM 号；此固件和 Fastboot 阶段都不应期待出现手机 COM 口。

   ```powershell
   $p=(Get-Location).Path # 从 SM8250-UMI checkout 根目录运行
   $raw="D:\fnnas\out\umi-usb-$(Get-Date -Format yyyyMMdd-HHmmss).raw"
   python "$p\tools\device\capture-usb-console.py" $raw --display
   ```

2. 让手机进 **bootloader Fastboot**。在另一个终端，**每次临时启动前**确认只连目标设备，序列匹配，`product=umi`、`unlocked=yes`、`is-userspace=no`，且当前 stock DTBO 对该候选的预检仍适用。设备或 DTBO 换过就重新预检。下面为这台已建档手机的两个镜像，不可互换次序。

   ```powershell
   $fb='D:\Android\platform-tools\fastboot.exe'; $s='ec04f57f'
   $reader='D:\fnnas-evidence-archive\uefi-usb-reader-pstore-20261204\final\Umi-USB-reader-pstore.img'
   & $fb devices
   & $fb -s $s getvar product
   & $fb -s $s getvar unlocked
   & $fb -s $s getvar is-userspace
   # 仅在上述结果符合时执行：
   $recorder='D:\fnnas-evidence-archive\umi-uefi-warm-reset-20261204\Umi-fdt-warm-reset.img'
   & $fb -s $s boot $recorder
   ```

3. 在摘要上记下 `USB replay ID` 后的 16 位十六进制数。**不用翻页或拍照**。看到 `NOT saved` 就停止，不要把上次日志当本次。继续翻到审计最后一页；本文件指定的候选在成功封存回放后显示 `Hold Volume Down to warm-reset to ABL Fastboot`。按住音量下键直到 Fastboot 画面出现。它调用 Umi `ResetSystem(EfiResetWarm)`，不是强制重启。若没看到该提示或屏幕报告 `EFI_RESET_WARM returned`，先停止，不启动读取器。Fastboot 出现后再次完成第 2 步的身份检查，再运行 `& $fb -s $s boot $reader`。读取器在 RAM 中启动 Linux，只读挂载 pstore，通过 ACM 反复传输上一轮的审计帧，不提供 shell，保留原先约 35 秒的自动重启。
4. 看到 `UFD1 END` 和本轮 ID 后，在第一个终端按 Ctrl+C。运行 `python "$p\boot\loaders\edk2\verify-fdt-replay.py" $raw 本轮16位ID "$raw.fdt.txt"`。只有 ID、字节数和 CRC32 全对才输出新文件。**传输完整**和**审计 PASS**是两件事：正确回放的 `INCOMPLETE` 也有诊断价值。

如果 ACM 已连接但报 `no retained frame`，优先排查温重启保留、pstore、是否隔了一次系统启动；如果根本未枚举，先看 `.events`。若已回原系统，可对管理员取出的 `/var/lib/systemd/pstore/console-ramoops-0` 直接运行同一个校验器。记录器封帧之前的崩溃、其他早期固件输出、Linux EFI 交接不在本路径覆盖范围。

## 复现和证据（2026-12-04，本地；未完成真机回放）

- 锁定 UEFI `48bc41218c480519bfd299c22205f44e418df9d0`；FnNAS `124e60d11e0a60d7cde64103e3a03420adbbf628` 加工作区输入，profile `umiLinux DEBUG CLANGPDB AARCH64`。按本目录 README 构建，然后在 Linux 运行 `python3 package-ram-diag.py --relay TESTED_FDT_PUBLISH_WRAPPER DEBUG_CLANGPDB NEW_RECORDER.img`。只替换已实测封装的 FAT 应用，保留 BootShim、FD 和静态 DTB。
- `python3 package-fdt-reader.py ARCHIVED_LINUX_CONTROL NEW_READER.img`（需可静态链接的 `aarch64-linux-gnu-gcc`）。只追加 initramfs 成员；历史 USB 阳性控制的内核和 DTB 字节不变，没有新构建 Linux。原控制 FnNAS `fcaf2200cf3bb93b53bf19b7648796734e1c8ad0`，Linux `4700e3adf3b24b39dd4929e9c6d62811ba3ccea8`，CSOT90，包 `5971a185589196093eb6894a936f4ddf91ce5cafcf2d55023b52130a3fbce54f`，历史 Run `45776441465` / Attempt `1`。
- 本地目录 `D:\fnnas-evidence-archive\uefi-usb-relay-20261204` 有 `SHA256SUMS`、构建/打包/测试日志、工作区输入摘要和候选 DTB。记录器 `d1e6462675c03a2fda21f8bb22ea4cb651135d2b19908389cf43a72e8fc98490`；读取器 `3f18dc09157817631c81ce7a9cdf7380d6f57f6c741c964780a24804f3d14f6f`。两个候选均通过归档 stock DTBO 第 11 项 `--protect-live` 预检。QEMU 的原探针翻页、横屏，relay 非 Umi 拒写，以及读取器 ELF 对模拟帧的回放/校验均已测试。以上不代替真机 USB 记录。

## 首轮拒写和重试

2026-12-04，首版记录器在已核对的 Umi 上临时启动；手机报告 `USB replay NOT saved (map, board, ranges or log bounds)`。没有本轮回放 ID，未启动读取器。主机后来从 COM11（`UMI-JOURNAL`）收到了恢复后的 Linux journal，不是 UEFI 审计。Linux 报告 ramoops 为 4 MiB、起点 `0xb0000000`，并归档了旧 console；这不能反推出 UEFI 当时的内存描述符或具体拒写原因。

诊断版记录器保留原写入条件，但在同一行分别报告 T（ABL 设备树和 ramoops 布局）、M（EFI 内存图）、R（区间遍历）、L（日志帧）。`0` 表示该组通过；`M1-gap` 为页面不在映射中，`M2-overlap` 为重复覆盖，`M3-type` 为类型不符，下一行是首个出错页面和描述符类型。`L1-line` 是输出行未完整结束，`L2-full` 是超过 64 KiB，两者不再混报。CRC 失败单列 `L4-crc`。任一组不通过都不写；只需抄代码和可选的 page/type，不用拍照。用新文件 `Umi-UEFI-recorder-codes.img` 临时启动，读取器仍用原来的 `Umi-USB-reader.img`。每次重新核对设备和 DTBO。

诊断版镜像 SHA-256：`b94be36f79dc8235dc3f974ccc4873a15945d49750740815ef8dd2dbacb1480f`。本地构建、输入指纹、读取候选镜像提取的 DTB 及预检记录位于 `D:\fnnas-evidence-archive\uefi-usb-relay-codes-20261204`。

## T2-board 真机结果与 ABL 板型匹配

2026-12-04，诊断版在真机显示审计 `PASS` 和 `T2-board M0 R0 L0`。板型检查拒写，后续 ramoops 节点布局检查尚未执行。本轮没有回放 ID。屏显和采集结果归档在 `D:\fnnas-evidence-archive\uefi-usb-relay-codes-20261204\device-20261204-185126`。

新版保留原 Umi 匹配规则，并接受一组精确的 ABL 根节点属性。按顺序匹配 `qcom,kona-mtp`、`qcom,kona`、`qcom,mtp`，同时核对完整 Umi 型号、`qcom,board-id=<0x2b 0>` 和 `qcom,msm-id=<0x164 0x20001>`。该组合依据归档的 stock DTBO 第 11 项、历史启动日志和候选 DTB 构造，本轮运行时属性字节仍待真机验证。拒写时屏幕会指出首个不匹配的字段。

新版镜像 SHA-256 为 `d9f2f89ae66bde019b96f565e525d3a0ad078c5c87b7dc4603e0ec63f598b0ad`。已通过 stock DTBO 第 11 项保护区预检、QEMU 拒写检查、板型字段负例和回放校验器测试。构建、封装和测试记录位于 `D:\fnnas-evidence-archive\uefi-usb-relay-abl-board-20261204`。USB 真机回放待验。

## COM7 真机采集与读取器重试（2026-12-04）

记录器显示了 `0000000035579C69` 和 `0000000088A2D9BD`。原读取器从 COM7 回传了 16 次 `no retained frame yet`，两个 ID 均未通过完整帧校验。原始字节、串口事件及运行记录保存在 `D:\fnnas-evidence-archive\uefi-usb-relay-abl-board-20261204\device-20261204-190459`。

原读取器只检查了一次 pstore。第 2 步所列的新版读取器会在 RAM 启动期间重试，并分别报告挂载、console 文件和帧的状态。镜像 SHA-256 为 `ff8e0609216cf8ea56c4f9067416161cd63d55a513047db37ed87ce774213b13`，复用上列 CSOT90 内核。封装检查、回放回归和归档 DTBO 第 11 项预检已通过，新版读取器的真机回放待验证。

## UEFI 温复位菜单与第二次读取器尝试（2026-12-04）

设备显示的 `Please select boot device` 菜单只有 `Internal Storage`、`USB Storage`、`UEFI Non-Block Boot Device`、`Power Off` 和 `Exit`，没有 Fastboot 或温复位项。菜单是启动设备选择器；UEFI 的 reset runtime service 不会自动变成菜单选项。与该次 profile 对应的生成源码 `UmiResetSystemLib` 已实现 `ResetSystem(EfiResetWarm)`，分派到 Umi 专用 `BoardReset(1)`，通过 PM8150 PON 类型和 SCM/PS_HOLD 复位；构建日志确认它和 `ResetSystemRuntimeDxe` 被编译。原诊断应用没有显式调用该服务，所以菜单不显示温复位操作；下述候选应用增加了显式调用并完成真机验证。

ID `0000000088767CBF` 的尝试使用了电源键组合强制重启，不应标作已确认的温复位。读取器镜像 SHA-256 `ff8e0609216cf8ea56c4f9067416161cd63d55a513047db37ed87ce774213b13` 通过 `fastboot boot` 启动，COM7 成功连接，但重复报告 `pstore=incomplete-frame` / `no retained frame yet`。采集文件没有完整 `UFD1 BEGIN/END` 帧，主机校验器拒绝该 ID；本次不是回放成功。完整运行记录、串口原始字节和校验结果位于 `D:\fnnas-evidence-archive\uefi-usb-relay-abl-board-20261204\device-20261204-192404`。

## UEFI 温复位候选（2026-12-04）

`Umi-fdt-warm-reset.img` 基于已真机启动的 FDT publication wrapper `b20ae5b992ccfe978bfc3c35cbb286867ecf991299ed62f81b112b095ad53760`，只替换 RAM FAT 中的 relay EFI 应用和 Android image ID；BootShim、Silicium FD、静态 CSOT DTB、内核和 initramfs 保留。新应用只在回放帧成功封存后，于审计最后一页响应 `SCAN_DOWN`，调用 `gRT->ResetSystem(EfiResetWarm, ...)`。锁定 Umi `UmiButtonsDxe` 将音量下键映射为 `SCAN_DOWN`。设备实测结果见下节。

候选 SHA-256 `7d98e119599cc39f6855c7954ed07de19ef4e45e3cd229ed2c375e4802b7cd4f`；relay EFI SHA-256 `63f9f55a3c9c7bc93bb9e6f7ce735f35b4721b7ef4a7bf4cce718720dc943c60`。FnNAS 基线 `f9aadc8ccbc35bcddd21eed700aebdcf0be063cc` 加归档工作区补丁；UEFI source `48bc41218c480519bfd299c22205f44e418df9d0`；profile `umiLinux DEBUG CLANGPDB AARCH64`，firmware-only；复用 Linux `4700e3adf3b24b39dd4929e9c6d62811ba3ccea8`、CSOT90、包 `5971a185589196093eb6894a936f4ddf91ce5cafcf2d55023b52130a3fbce54f`，没有新构建内核。新应用构建成功，QEMU 主机 AAVMF 上的非 Umi relay 拒写检查通过，stock DTBO 第 11 项 `--protect-live` 预检通过。构建、封装、校验、补丁和输入摘要位于 `D:\fnnas-evidence-archive\umi-uefi-warm-reset-20261204`。

## 候选镜像实机验证（2026-12-04）

设备显示完整回放 ID `00000000AAF9E282`。在审计末页按住音量下键后，用户确认设备回到 Fastboot，验证了这次是 UEFI `EfiResetWarm` 流程，而非此前的电源键强制重启。随后对已核验的 `umi` / `unlocked=yes` 设备运行 `fastboot boot` 启动 pstore reader；命令返回 `OKAY`，未执行刷写。USB 回放校验器以该 ID 验证出完整帧；FDT 审计为 PASS，ABL 和 EFI 数据均为 527685 字节、CRC32 `FC1DE373`，不同指针且内容一致。该审计只覆盖一个固定 tuple，REUSE/CMA/MEMRSV 不在覆盖范围内。

reader 结束后 USB ACM 断开，主机在 24 秒内未枚举 Fastboot 或 ADB；用户随后确认设备已回到 fnOS。完整物理运行记录、原始串口字节、事件日志、校验报告和 SHA256SUMS 位于 `D:\fnnas-evidence-archive\umi-uefi-warm-reset-20261204\device-20261204-201253`。`outcome.txt` 记录了运行结果及 reader 结束后的设备状态。
