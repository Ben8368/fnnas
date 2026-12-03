# 小米 10（Umi）原生 fnOS OTA 实施方案

**2026-12-02 修订稿**　项目代码以 `codex/qualcomm-sm8250` 的 `a078f83655def412ce69c6df34d200846d193cce` 为审阅基线。真机结论来自同日的串口与网页记录，测试范围为一台小米 10、`csot-90` 档位，用户确认测试存储为空。

**首个交付目标改为验证 `fnOS 1.1.31 → 1.2.1202` 在保留 Umi 内核时能否安全复用。** 这条路径已通过飞牛 Web「系统更新」完成安装和自动重启，管理页显示 1.2.1202，重启后仍运行 `6.18.66-csot90-sm8250`。升级清单实际包含官方内核、模块和固件。下一阶段优先复现这次混合包事务、核对 Boot 和板级文件的实际变化、验证有数据场景，再决定是否将这一精确组合列为支持路径。Umi 内核需要换版时，再接入单 Boot 的候选构建、受控提交和恢复流程。[真机实测总结](../../../../out/umi-ota-live-20261202-095055/OTA真机更新实测.md)

## 一、12 月 2 日真机结果

| 检查项 | 已记录的结果 | 对方案的影响 |
| --- | --- | --- |
| 发现更新和重启 | 北京时间 09:51 检查到 1.2.1202，09:58:34 确认更新及自动重启，系统事件记录 10:10 启动。新系统到达 `multi-user.target`，Web 恢复，更新页显示“自动更新已关闭，暂无可用更新”。 | 该版本组合的原生界面、安装入口和自动重启已经跑通。保留这条路径作为复现样本。[网页事件与进度](../../../../out/umi-ota-live-20261202-095055/ota-events.tsv) · [重启后系统日志](../../../../out/umi-ota-reboot-20261202-101245/system.log) |
| 官方包事务 | `trim-update` 记录 `LiveUpdate` 更新、`preupdate`、软件包安装、`postupdate`。12 个可见更新项均报告成功，尾部可见 `dpkg` 返回 0 的记录。官方包包括 `linux-image-6.18.18.c1276-trim`、同版模块和头文件、ARM64 内核元包、`firmware-linux-trim` 及 `trim`。 | 按实际混合事务复现。原生构建对已知供体包名做的 APT pin 覆盖有限，实测出现了新包名和 dpkg 调用。官方包归档、完整调用参数和最终包状态待补采。[更新清单](../../../../out/umi-ota-live-20261202-095055/OTA检查分析.md) · [确认更新后的日志](../../../../out/umi-ota-live-20261202-095055/after-confirm.log#L589) · [RootFS 策略](../../../../make-fnnas/qualcomm/sm8250/scripts/native-rootfs.py#L452) |
| 实际启动内核 | OTA 前后均为 `6.18.66-csot90-sm8250`。已见官方内核包报告成功，首启内核继续使用 Umi release。采集中缺少 Boot/DTBO 块设备前后摘要及模块、固件全量清单。 | 将这次结果记为“fnOS 用户态升级通过，启动仍使用 Umi 内核”。下一轮验证是否保留了完全一致的 Boot 与板级文件。Umi 内核切换待单独验收。[更新前内核日志](../../../../out/umi-ota-live-20261202-095055/kernel-complete.log#L2) · [更新后内核日志](../../../../out/umi-ota-reboot-20261202-101245/kernel.log#L2) |
| 存储与 ACL | 更新后页面仍显示存储空间 1 为 160.14 GB、已用 48.5 MB。事件日志记录 Windows ACL 转换成功。本轮使用空白存储。12 月 1 日有 Basic 卷及测试文件跨重启的记录，那次未经历本轮 OTA。 | 下一轮需用非空测试卷验证 OTA 前后内容、普通用户 ACL、回收站和恢复能力。ACL 转换需列入数据迁移清单。[实测摘要](../../../../out/umi-ota-live-20261202-095055/实测摘要.json) · [存储验收](../../../../make-fnnas/qualcomm/sm8250/docs/umi-storage-layout.md) |
| 升级后启动 | `resize-rootfs.service` 实际执行，发现 `userdata` 不是最后一个分区，自停用并以状态 1 退出。Docker 在升级前已有连接错误，重启后 `docker.service` 连续失败，`docker.socket` 可见 `service-start-limit-hit`。Wi-Fi、USB 网络和 Web 在启动后恢复。 | 核查升级前后 mask、unit 启用状态及触发者。`resize-rootfs` 必须在有、无尾部数据卷的两种布局上验证，不能依赖“不是最后一个分区”兜底。Docker 按升级前已有故障追踪，包含容器可用性承诺时补测。[扩容服务日志](../../../../out/umi-ota-reboot-20261202-101245/system.log#L292) · [Docker 启动日志](../../../../out/umi-ota-reboot-20261202-101245/system.log#L2451) |
| 应用与共享 | 相册和影视可打开，影视样片 CPU 转码通过、硬件转码失败。相册任务运行完成，人物聚合与增强模型功能仍待测。厂商更新说明提示升级将关闭 WebDAV、FTP、NFS、DLNA。 | 上述应用结果只覆盖已测功能。共享协议按通知核对状态变化，并按用户配置验证启用和访问。既有硬件能力、网络告警与 OTA 造成的配置变化分别与升级前状态对照。[应用实测](../../../../out/umi-ota-live-20261202-095055/OTA真机更新实测.md) · [官方更新说明的页面记录](../../../../out/umi-ota-live-20261202-095055/OTA检查分析.md) |

日志采集覆盖首次确认至 10:09:59，以及主机重新连接后从 10:12:45 开始取得的系统和内核日志，含重启后的启动回放。日志索引和两段原始记录在 `SHA256SUMS.txt` 中可校验。重启期间的现场、包字节及签名验证细节仍需补证。原始日志留在本地 `out/`，对外引用使用脱敏摘录。[实测证据摘要清单](../../../../out/umi-ota-live-20261202-095055/SHA256SUMS.txt)

## 二、复现同一官方混合包并确定接入点

1. **固定实验输入。** 在可丢弃的 ARM64 QEMU 副本中重放 1.1.31 → 1.2.1202。沿用只读审计过的 `rockchip_1253` 官方 ARM64 归档，记录其压缩字节 SHA-256 和实验磁盘的实际版本。用真实升级包、渠道、发布清单、官方签名校验结果和各包摘要锁定样本。若 OTA 服务已无法提供原包，先补齐合法保留的原始包，再将此次原样重放标为通过。如果暂时无法取得原包，保留本次实测结论，并用可取得的版本验证通用流程。其他版本的重放另记组合。[底包锁](../../../../make-fnnas/qualcomm/sm8250/sources/fnos-upstream.lock) · [底包审计](../../../../make-fnnas/qualcomm/sm8250/scripts/base_image.py)
2. **沿实测阶段补齐调用链。** 从已确认加载的 `liveupdate.hdl`、底包中的 `liveupdate` 和日志里的 `trim-update` 入手。记录包验证、`LiveUpdate` 更新自身、`preupdate`、各次 dpkg 调用与维护脚本、`postupdate`、服务重启及重启请求的顺序。查明最早一次系统变更，尤其是 `LiveUpdate` 自身是否先写入。脚本名是取证线索，接入接口需证明在改包前有效并覆盖 UI 和后台入口。继续观测官方为何在运行 Umi release 时显示完成，核对再次检查和是否会重复推送内核更新。[更新安装日志](../../../../out/umi-ota-live-20261202-095055/after-confirm.log#L1) · [只读采集摘要](../../../../out/umi-ota-baseline-20261202-094643/采集摘要.md)
3. **比较两次启动和磁盘状态。** 检查 dpkg 状态、包文件清单、实际路径与写入者，包括 `/boot`、运行内核的 `/lib/modules/<release>`、模块加载配置、固件、UFS 只读规则、系统服务 drop-in、证书、扩容服务和 fstab。真机采集 Boot/DTBO 前后摘要、根与数据卷 UUID、GPT、UFS LUN 和数据卷 ACL。QEMU 用于隔离风险和重放，实际 ABL 和分区行为由获准的真机验证。[板级服务策略](../../../../make-fnnas/qualcomm/sm8250/scripts/native-rootfs.py#L94) · [UFS 保护规则](../../../../make-fnnas/fnnas-files/different-files/xiaomi-umi/rootfs/etc/udev/rules.d/90-umi-ufs-protect.rules) · [证据采集脚本](../../../../make-fnnas/qualcomm/sm8250/scripts/collect-boot-evidence.sh)

如果存在合适的扩展入口，就在验证过的手动安装和后台更新入口应用同一兼容判断。若暂时只能人工核对候选、预备恢复并监督升级，支持范围停留在维护者可复现的实验路径。`postupdate` 出现在日志中的事实只用于定位事务尾部，能否暂停自动重启需要另证。

## 三、根据兼容结果选择内核处理方式

兼容记录绑定起始及目标 fnOS 构建、更新渠道、官方清单和包摘要、板级/profile、运行内核及其包摘要。附上升级器版本、依赖的 ABI、允许方式和证据。当前记录可填入“已观察到成功”，包摘要、写入审计和恢复测试补齐后再标记“受支持”。同版本重打包、跨版本升级或换 profile 重新判断。

| 更新要求 | 处理方式 | 通过条件 |
| --- | --- | --- |
| 已实测的混合包允许保留 Umi 内核 | 官方原界面按原签名包执行。用配套的 Umi 内核、模块和受控固件继续启动。先用记录中这条 1.1.31 → 1.2.1202 验证。 | Boot/DTBO 读回匹配前值，Umi 模块与固件符合清单，官方包依赖和 dpkg 状态正确，resize、数据卷和 ACL 回归通过，更新页确认完成。官方包新增或替换的文件纳入差异清单。 |
| 某个目标确实为纯用户态 | 沿用相同的版本和功能核验，确认实际包和脚本不要求更换启动内核。 | 该组合独立验收。现有混合包记录仍归入上一行。 |
| 目标依赖新 ABI 或现有 Umi 内核无法支持 | 针对目标版本移植有明确来源和许可的源码变更，用 Umi 构建链产出同源 Image、DTB、模块、initramfs 及适用的 OpenZFS。 | 官方依赖和真实成功判定可以正确满足。验证新 ABI、模块字节、vermagic 与符号，按单 Boot 流程通过首启和恢复。若厂商强制校验官方内核身份而无兼容入口，暂停这个组合。 |

每次新内核构建都从 Linux Stable 解析最高正式 6.18.y，编译及回归使用同一 Linux commit。官方包的版本字符串不作为可混用二进制模块的依据。对 1253 中内建的 `trimafs` 及项目现有 `trimafs/trimacl` 兼容补丁，验证普通用户允许和拒绝、文件下载及回收站。未知补丁冲突停止，跳过项保留精确摘要和理由。官方包保留真实 dpkg 状态，板级包管理自己的模块、固件和 drop-in。旧镜像保留了供体包记录并清理了相应旧文件，支持包上线前需核对存量机的文件归属和实际状态。[trimafs 兼容记录](../../../../make-fnnas/qualcomm/sm8250/docs/umi-trimafs-vm.md) · [内核包构建](../../../../make-fnnas/qualcomm/sm8250/kernel/packaging/build-deb.sh) · [内核发布工具](../../../../make-fnnas/qualcomm/sm8250/scripts/kernel-release.py)

## 四、板级保护、单 Boot 提交和恢复

### 保留 Umi 内核的首个里程碑

- 先处理 `resize-rootfs.service`。核对升级前的 mask、官方安装前后的 unit 与链接和首次重启时的启用者，找出板级策略失效或缺失的时点。证明升级和重启都不会把 `userdata`、GPT 或尾部存储纳入厂商扩容流程。现有 `umi-grow-rootfs` 仅在明确匹配的布局扩至该分区边界。[RootFS 掩码实现](../../../../make-fnnas/qualcomm/sm8250/scripts/native-rootfs.py#L413) · [Umi 扩容范围](../../../../make-fnnas/qualcomm/sm8250/docs/umi-storage-layout.md)
- 保持 `userdata` 的 Btrfs 顶层根 `subvolid=5`、根 UUID 和实际分区边界。现有 `renas -b xiaomi-umi native` 是首装组装入口，会生成新根 UUID。OTA 复用验证规则并在现有根上更新文件，首装的大镜像 sparse 路径继续用于首次安装或明确授权的重装。[RootFS 策略](../../../../make-fnnas/qualcomm/sm8250/scripts/native-rootfs.py) · [Boot/RootFS 配对校验](../../../../make-fnnas/qualcomm/sm8250/scripts/verify-release.sh) · [Sparse 转换](../../../../make-fnnas/qualcomm/sm8250/scripts/make-sparse-image.sh)
- 用带测试数据的独立卷做升级和恢复演练。升级前固定系统、账号、ACL、应用数据库、数据卷元数据和测试内容的基线，保存可还原的配套系统备份。Windows ACL 转换可能涉及数据卷状态，恢复演练需覆盖这一步。飞牛配置导出补充账号和设置，另按实测记录其未覆盖的配置和数据。[飞牛配置还原范围](https://help.fnnas.com/articles/v1/settings/sysrestore)

### 需要更换 Umi 内核时

1. **预检和暂存。** 核对 Umi/profile、实际分区身份和容量、根 UUID、供电、空间及现装 DTBO。按项目要求完成原厂 DTBO 预检。如果设备安装过随完整包提供的 LineageOS DTBO，额外确认现装来源、实际摘要和活动索引，验证候选 DTB overlay。先读出本机旧 Boot，记录长度、分区容量和 SHA-256，并在机外复读备份。以受信任的固定模板和同一构建的输入组装 ABL v2 Boot，使用本机现有根 UUID，并验证加载窗口、cmdline、initramfs fstab、Btrfs、模块及镜像字节。旧模板用于组装，实际旧 Boot 用于恢复。[Boot 配对](../../../../make-fnnas/qualcomm/sm8250/scripts/build-boot-pair.sh) · [initramfs 生成](../../../../make-fnnas/qualcomm/sm8250/scripts/build-initramfs.sh) · [ABL 打包](../../../../make-fnnas/qualcomm/sm8250/scripts/build-boot.sh)
2. **提交。** 模块保留旧版与候选版，避免相同 release 名称互相覆盖。先验证官方事务成功、包管理一致并且重启可控，再由独立提交器仅写入经核验的唯一 `boot`，刷新并按候选长度回读比对 SHA-256。包维护脚本负责暂存，Boot 写权限限定到经验证的单个节点。分区提交需明确授权。事务状态保留前后摘要和当前步骤，重启或重试先根据实读摘要和包状态继续或转入恢复。匹配旧摘要仍需检查用户态是否已改动，两个摘要均不匹配时停止自动提交。[板级定义](../../../../make-fnnas/boards/xiaomi-umi.yml) · [安装预检](../../../../make-fnnas/qualcomm/sm8250/docs/flash-acceptance.md)
3. **首启和救援。** 核对实际运行的内核、模块、根与数据卷、ACL、健康检查和官方界面，再确认事务。小米 10 按单 Boot 设计，参考机 Fastboot 记录 `boot` 为 128 MiB、`dtbo` 为 32 MiB，另有 128 MiB 独立 `recovery`。单 Boot 掉电可能导致系统无法启动。首版通过电脑进入 ABL Fastboot 恢复机外旧 Boot，并在需要时从经验证的维护环境恢复配套系统、模块和已迁移的数据库或卷元数据。RAM Recovery 当前覆盖 USB 摘要和特定布局的只读 GPT 检查，独立恢复入口与受限写入有待实机验证。[分区预检记录](../../../../out/device-capture-ec04f57f/fastboot-preflight.txt) · [Recovery 现有能力](../../../../make-fnnas/qualcomm/sm8250/boot/abl-android-v2/recovery/protocol.go)

系统子卷和快照可作为后续方案，需另行验证存量迁移，配套调整 cmdline、initramfs、fstab 和镜像校验。状态、数据库和共享数据应有独立恢复边界。无人值守恢复取决于坏 Boot 时能否进入经验证的独立环境。

## 五、交付顺序与验收结果

| 阶段 | 交付物 | 完成条件 |
| --- | --- | --- |
| 已完成的观察 | 2026-12-02 真机原生 Web OTA、自动重启及应用抽查记录。 | 记录 fnOS 1.2.1202 可用，Umi 启动内核保留同一 release，官方内核包报告成功，测试卷可见。 |
| 下一阶段 | 复现原混合包、固定实际包摘要，取得完整调用时间线和前后差异。定位 `resize-rootfs.service` 的启用来源。 | 核对首次系统变更、签名、受影响包和文件、重启以及升级器成功判定。证明板级保护可覆盖实测路径，定位无法覆盖的入口。 |
| 首条受支持路径 | 在非空测试卷上重跑相同混合 OTA，使用原 Umi 内核，提交签名兼容记录和机外恢复材料。 | 升级前后 Boot、DTBO、根 UUID 和 GPT 经过实读对照，模块和固件符合清单。测试文件、ACL、存储池、Web、启用的服务和恢复演练通过。官方页面无重复推送。该条结论绑定具体升级包和 profile。 |
| Umi 内核联动 | 按同一内核/镜像流程构建候选，以一条确需换内核的官方 OTA 验证 Boot 提交与回读。 | 隔离副本覆盖包失败、重复执行、掉电、提前重启，获准真机证实运行新 Umi 内核，并能从 Fastboot 恢复配套旧系统。 |

兼容记录由维护者签名，覆盖官方包摘要、Umi 产物及模板输入。拟在新镜像预置验证公钥，存量机通过板级支持包登记当前内核、根 UUID、DTBO 和机外恢复副本。官方签名继续由原更新器验证。

每次保留内核、fnOS 用户态和 OTA 的各自结果。内核记录源 SHA、Linux SHA、profile、内核包 SHA-256、模块字节和 vermagic、构建与审计日志。fnOS 用户态记录版本、启动、实际读写、普通用户允许和拒绝及已启用服务。OTA 记录原包摘要、事务阶段、前后 Boot/DTBO、重启、再次检查与恢复证据。CI 为可选构建来源，使用时记录 Run ID、Attempt 和实际结果。发布通过现有本机受控工具，标签指向精确源码 SHA，分发前核对逐文件 SPDX、来源和对应源码义务。[项目维护约定](../../../../AGENTS.md) · [发布流程](qualcomm-stage3.md)

原讨论记录。[飞牛原生OTA方案](chatgpt-conversation://6b0eb3d2-c38c-83e8-a097-631f2488a75a) · [实现原生OTA](chatgpt-conversation://6b0e9b09-0538-83e8-a40e-2914774ee62a) · [Rootfs刷机方案比较](chatgpt-conversation://6b08e892-acac-83ea-ae6c-2aa514c39a9e)

## 六、仓库内的复现工具

原生镜像包含 `umi-ota`，并记录所用内核包的来源。已装设备可将 [脚本](../../../../make-fnnas/qualcomm/sm8250/scripts/umi-ota.py) 复制到临时路径，以 `/usr/bin/python3` 执行 `snapshot`。已有镜像缺少内核包记录时仍可采集和对比。签名预检需要从该镜像对应的构建记录核实内核来源。

| 命令 | 检查内容 |
| --- | --- |
| `umi-ota snapshot --backup-boot /path/to/new-boot-old.img > before.json` | 从 Umi 单 Boot 和 DTBO 分区读取完整摘要。将 Boot 备份写入新文件并回读。记录根 UUID、GPT、运行中 Umi 模块的字节与 vermagic、固件、扩容策略和 dpkg 状态。 |
| `python3 umi-ota.py inventory /path/to/vendor-ota` | 对原始更新清单、软件包和随包脚本做逐文件摘要。保留原始目录结构。 |
| `python3 umi-ota.py timeline journal.log > timeline.json` | 从 `journalctl -o short-monotonic` 日志提取 `LiveUpdate`、包更新及前后脚本的时间、PID 和行号。2026-12-02 的原始日志中，`LiveUpdate` 报告成功后才进入 `preupdate`。完整调用参数和签名时机仍需另采。 |
| `umi-ota snapshot > after.json` | 重启后再次采集同一设备。 |
| `python3 umi-ota.py compare before.json after.json --source 1.1.31 --target 1.2.1202` | 要求发生重启并达到目标版本，Boot、DTBO、根、GPT 和 Umi 受保护文件一致，扩容防护生效且 dpkg 状态干净。单独列出官方包、`/boot`、固件目录、模块加载和内核 hook 的差异，供复核。 |

正式兼容记录由维护者在完成数据卷、ACL 和恢复演练后签发。`preflight` 接受 `snapshot directory record signature public_key boot_backup --channel CHANNEL --target VERSION`。机外传回的 `boot_backup` 必须和 `before.json` 中的实际分区匹配。使用从可信渠道取得的维护者公钥，签名格式为 `openssl dgst -sha256 -sign PRIVATE_KEY -out RECORD.sig RECORD.json`。记录包含 `schema: 1`、`board: xiaomi-umi`、`status: supported`、`mode: retain-umi-kernel`、`source_version`、`target_version`、`channel`、`kernel`（与快照中的对象一致）、`dtbo_sha256`、`ota_files`（`inventory` 输出）和 `evidence_sha256`（验收材料摘要）。飞牛更新器仍负责验证厂商签名、安装和重启。`compare` 的通过范围限于它输出的检查项，存储读写、普通用户权限、回收站和恢复流程由实机验收单独记录。

12 月 2 日第二轮将 OTA 后 Boot 分区的前 28,766,208 字节与刷入镜像对照，摘要一致。DTBO 与刷入前读取的摘要匹配，厂商 `resize-rootfs.service` 在 Umi 条件控制下跳过。该轮缺少升级前完整 Boot 分区摘要。原始 OTA 字节、非空数据卷恢复演练与受支持签名记录仍待补齐。[第二轮现场记录](../../../../out/umi-ota-followup-20261202/真机跟进.md)
