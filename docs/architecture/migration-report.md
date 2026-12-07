# SM8250-UMI 独立化迁移报告

验证日期：2026-12-07（Asia/Shanghai）。测试为本地 Ubuntu 24.04 WSL / Windows 主机侧验证，**不是 GitHub Actions 运行结果，也不是新增真机验收**。

## 1. 基线、目录与迁移清单

- 迁移前 `codex/qualcomm-sm8250`：`7d9aa60aabb050ba55fc054d5582b9a45e1998a3`，工作区干净。开发分支仍指向该提交；迁移在 `codex/sm8250-umi-standalone` 进行。
- 核心目录迁移提交：`8b73cc76836decec1ac87cbe2fd1e625c1a30257`；调用方收尾：`85f299a220db82f56f031f2d37d037017532e728`。
- `main`、`origin/main`、`upstream/main` 未动，均为 `9b1410b61e9f3a5441a1befa42831f4f732ae278`。保留原有 Git 历史和远程配置。未推送、未改默认分支、未创建 Release。

| 迁移前 | 迁移后 | 移动范围 |
| --- | --- | --- |
| `make-fnnas/qualcomm/sm8250/kernel/` | `platforms/qualcomm/sm8250/kernel/`、`devices/xiaomi/umi/kernel/` | SoC 选源、补丁、打包工具；板级 DTS、CSOT 配置和验证分开 |
| `…/sources/` | `platforms/qualcomm/sm8250/sources/`、`distributions/fnos/sources/` | Armbian、MiSeed、TRIM、底包与 ISO 锁；764 个文件的内容完全相同 |
| `…/boot/abl-android-v2/` | `boot/formats/android-boot-v2/`、`devices/xiaomi/umi/boot/abl/` | Android v2 packer、基线、板级 DTBO 脚本、RAM 探针和 Recovery 回归 |
| `…/boot/uefi/` | `boot/loaders/edk2/`、`devices/xiaomi/umi/boot/edk2/` | EDK2 和 Git 子模块锁、构建、封装、FDT 验证及设备专属覆盖；新增 `boot/chains/qualcomm/sm8250/umi.yaml` 描述实际交接状态 |
| `…/scripts/` | `tools/build/`、`tools/source/`、`tools/verify/`、`tools/device/`、`distributions/fnos/scripts/` | 编译、发布、只读审计、设备工具和发行版编排分开；保留原生镜像实现及回归 |
| 通用板级注册和 Umi 覆盖；`…/userspace/` | `devices/xiaomi/umi/board.yaml`、`rootfs-overlay/`、`userspace/` | 设备身份、启动及存储策略、音频 / LTE / 视频运行时组件 |
| `…/docs/` | `docs/`、`docs/xiaomi-umi/` | 原有硬件、构建、存储、OTA 和真机记录；归档仍在原位置 |

逐文件核查 1,025 个迁移文件，没有缺失目标。八个证据文件的内容不变；Btrfs P0 说明仅更新三条链接。外部真机图像、串口记录、校验清单留在原归档（没有移入 Git）。完整路径映射和逐文件核查在本地 `out/migration/map.json`、`out/migration/audit-moves.log`。也可执行 `git diff -M --name-status 7d9aa60aabb050ba55fc054d5582b9a45e1998a3..HEAD` 查阅历史对照。

## 2. 上游耦合、授权与供应链

- 新入口通过回归后，移除了通用 `renas` / `rekernel`、旧 root composite action、其他 SoC 板级构建文件、通用镜像/内核 Actions 和过期 Release 清理工作流。没有 `make-fnnas/` 活跃目录或兼容转发脚本；无须同步 FnNAS main。
- **唯一遗留网络入口**：`fnos-upstream.lock` 的 `rockchip_1253` 是已核验官方 fnOS ARM64 归档的公开历史镜像，下载 URL 仍在 `ophub/fnnas`。无已经验证字节等价的独立下载源；不替换为未经验证的 URL。指定相同锁定字节的本地文件可离线审计和组装。历史直链与未验证 SHA 的签名下载指针不作为默认 donor，未保存签名查询串、凭据或新固件。
- `LICENSE`、随代码提供的许可证和保留文件的 SPDX/版权行经逐文件比较未发现丢失。原始 FnNAS GPL 义务、misaka-link、Linux/Armbian、colorgarden、MiSeed 的 AGPL/GPL/BSD、TRIM、EDK2 BSD-2-Clause-Patent 与子模块、QRTR/TFTP BSD-3-Clause 的出处和许可保留。见 [NOTICE](../../NOTICE.md)、[保留许可摘要](../../LICENSES/retained.sha256)、[源码锁](source-locks.md)。这不是对 fnOS 专有用户态或 Xiaomi/Qualcomm 厂商固件的再分发授权。

## 3. 独立入口与 Actions

- `tools/source/fetch.sh` 面向 Linux Stable、锁定 EDK2、历史 boot donor 或 fnOS 归档；`tools/build/kernel.sh` / `ci-build.sh` 独立选源、构建、保留配置和产物证据，不挂载发行版 RootFS；`tools/build/boot.sh` 直接打包 Android v2 且不覆盖现有输出。
- `tools/build/uefi.sh` 构建 Linux-only 实验固件；`tools/build/image.sh` 对接 fnOS；`tools/verify/image.sh` 负责审计与验证。`tools/verify/acceptance-probe.sh` 仅生成主机侧探针，不调用设备。`tools/device/info.sh` 只读板级元数据。
- `ci.yml` 执行仓库回归；`build-kernel.yml` 以未来独立 `main` 为默认，保留 Build Run/Attempt、包摘要及人工 fnOS 验收交接。`build-uefi.yml` 独立校验 pin、构建与封装，只归档日志/摘要；`build-android-boot.yml` 跑 ABL 夹具；`build-fnos.yml` 做官方底包审计；`build-fnos-image.yml` 做合成 ext4/Btrfs 镜像夹具，不在公有 runner 公开真机所需专有数据。
- `release.yml` 只审查已提升标签的元数据。真实发布仍由本地 `kernel-release.py promote` 明确选择仓库、分支和操作者，核验证据、标签和资产摘要。没有自动提升、刷机或清除记录的 CI。真机验收仍按 [人工流程](../device-acceptance.md)。

## 4. 启动与发行版状态

- **ABL**：保留当前主线 Android Boot v2 安装路径、stock DTBO 预检、Btrfs 顶层 ID 5、根 UUID、模块字节与 vermagic 校验。没有重新刷机。
- **UEFI**：迁移后的 EDK2 与十个锁定子模块重新获取并构建。保留 GOP、EFI 内存图、FDT 发布、UEFI 温复位及 USB/pstore 回放的历史证据。新构建没有做手机测试；仍不能宣称 Linux EFI Stub、`ExitBootServices()` 或 fnOS UEFI 启动成功。
- **U-Boot**：仅定义扩展位置和证据条件；FIT/extlinux/GRUB/EFI Stub 不冒充固件支持。Debian/Ubuntu 仅预留发行版边界。见 [启动架构](boot-architecture.md)。

## 5. 测试实录

日志、人工验证脚本与 SHA 清单位于本地 `out/migration/`（Git 忽略）。下表 `PASS` 的范围仅为所在行。

| 检查 | 状态 | 实际结果 / 日志 |
| --- | --- | --- |
| 迁移前 host CI 回归 | PASS | `baseline-ubuntu.log`；轻量 WSL 缺 `patch`，最终使用完整 Ubuntu 发行版 |
| `git diff --check`、Shell `bash -n`、YAML/JSON、相对链接、锁文件、SPDX/许可 | PASS | `ci-final.log`、`audit-moves.log`；Actions 额外通过 `actionlint` v1.7.7（`actionlint-binary.log`，非 GitHub 实跑），并核对三个上游 Action 标签的 pin（`actions-pins.log`） |
| ABL、CSOT DTB、发布/补丁策略、串口注册、充电限制 | PASS | `ci-final.log`；Python 主机套件、fixture DTBO fail-closed、37 项充电检查；ARM64 PTY 单独通过 |
| Windows ABL Python | PASS | `boot-windows.log`；15 项中 3 项 Linux/ARM64 条件测试在 Windows 跳过，Linux 环境另验 |
| 实际 Android v2 重封装与 RAM 探针 | PASS | `boot-smoke.log`；检查真实历史 donor 的 Image/ramdisk/DTB 字节、根 UUID、已存在输出拒绝覆盖、独立探针 SHA-256 |
| ARM64 RAM Recovery / QEMU / PTY | PASS | `go-tools.log`；Go 1.22.2 交叉编译及 QEMU 用户态回归，Linux 配置来自已验历史包（不是 6.18.67） |
| 原生/底包/OTA 等 Python 主机回归 | PASS | `distro-root.log`；67 项全部通过（guestfs/KVM、分区 ext4/Btrfs 夹具、RootFS 与 OTA 逻辑） |
| 官方 ARM64 donor 读审计与提取 | PASS | `donor.log`；1,838,854,224 字节 `rockchip_1253`，归档 SHA-256 `0453f9b98cf1cdc8b710fc7f1b040c73160d10d5f66b131cfaf722226c877066`，guestfs 只读 |
| fnOS 原生 6.18.65 离线组装 | PASS | `native-smoke-final.log`：工程 `85f299a220db82f56f031f2d37d037017532e728`，历史包源码 `f4d9abb5e0badaa9a0b1670e74d85917ce762d2c`、Linux `4700e3adf3b24b39dd4929e9c6d62811ba3ccea8`、`csot-90`、包 SHA-256 `156246d3f74346fb8d718810e3c3e7f2c749407d9f9659ea6a5b10c647889c4e`。归档 stock DTBO 11 项通过；同一根 UUID、fstab、Btrfs ID 5、601 个镜像内模块和 vermagic 验证通过；输出校验清单见 `native-evidence/SHA256SUMS` |
| 原生组装首轮 | FAIL | `native-smoke.log`：构建脚本在本地帮助文本编辑期间返回 EOF；固定代码快照重新从底包组装，不沿用首轮镜像 |
| EDK2 选源/编译、FAT 与四种包装校验 | PASS | `uefi-build.log`、`uefi-compile.log`、`uefi-evidence/SHA256SUMS`；工程 `8b73cc76836decec1ac87cbe2fd1e625c1a30257`、UEFI `48bc41218c480519bfd299c22205f44e418df9d0`、`umiLinux DEBUG CLANGPDB AARCH64`；无 Linux 内核输入 |
| EDK2 FDT QA / EFI 应用（QEMU） | PASS | `qemu-current.log`：新编译的 FDT audit 和 relay 均通过；3 秒、9 秒复位探针 `qemu-reset.log` 通过 |
| EDK2 GOP 横屏 QEMU | PASS | `qemu-landscape-retry.log`：1080×2340 scanout、逆向旋转、留白和翻页通过；首轮 `qemu-landscape.log` QMP 截屏超时（FAIL），重跑使用同一 EFI 二进制 |
| 单独回放旧版 FDT 诊断 EFI | FAIL | `qemu-fdt.log`：归档旧应用不满足现行 v2 marker 检查；未用于推断新版失败或真机成功 |
| EDK2 USB/pstore/FDT 回放 | PASS | `ci-final.log` 的帧测试，`uefi-relay-old.log` 的板级拒绝测试，以及 `usb-archived.log` / `usb-identical.log`：复原的历史真实帧内容与已归档报告逐字节一致 |
| 最高正式 6.18.y 解析、校验准确来源及冲突复现 | PASS | `kernel-evidence/kernel-source.tsv`、`kernel-baseline-exact.log`；迁移前后对相同 Linux SHA 均在同一补丁停止 |
| Linux 6.18.67 `csot-90` 完整构建、内核包、同版模块等回归 | BLOCKED | `kernel-build.log`；准确提交 `18432203ad73e7a43af5a25973d8c8f0746a8121`，Armbian `0005-ASoC-qcom-sm8250-Add-tdm-support.patch` 第 5 hunk 冲突，补丁 SHA-256 `0862b20784dfe2f1fb605623302cbe9aaa00894eaef6306c3050f6f29b9250f5`。无跳过、无回退、无新包摘要 |
| GitHub Actions、远程发布、重新连接/刷写验收、OTA 或完整 Linux EFI 交接 | NOT RUN | 没有运行 ID 或 Attempt；无远端写入或物理硬件操作；历史真机记录继续有效于原测试范围 |

## 6. 发布前维护者工作

1. 审查 Linux 6.18.67 TDM 生命周期改动或后续最高正式 tag；变更审计后用准确 Linux SHA 重建，运行同版 DTB/模块/启动回归。把源 SHA、profile、包 SHA-256 和完整证据一同保留。不能用本次历史包的镜像测试代替新内核验收。
2. 由维护者决定新仓库地址和 `main`，首次推送前明确审核远端策略；实际运行 CI 后记录 Run ID/Attempt。若脱离历史底包镜像端点，先验证新下载源的真实归档摘要和授权。勿在原仓库执行默认分支切换或自动清理。
3. 在另行授权、确认 stock DTBO 后完成新产物的真机测试。内核、fnOS 用户态及 OTA 分开记录，再由本地工具对准确源码 SHA 打标签。UEFI Linux 交接与 U-Boot 为独立后续工作。

**结论：已具备独立项目结构，已解除 FnNAS 源码、常规构建入口和 CI 同步耦合，保留官方底包历史镜像作为可选的下载来源。保留既有 ABL、EDK2 和 fnOS 实现及重要真机证据。可以审查并筹备独立仓库，但不能发布新的已验收内核或真机镜像。**
