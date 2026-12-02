# 小米 10 原生 fnOS 真机验收

`native` 可直接使用本地编译并锁定来源和摘要的内核包，也可使用 CI 产物。默认完整包含 `dtbo.img`、`boot.img`、`rootfs.img`、`lineage-dtbo.json` 和 `SHA256SUMS`。`boot.img`、`rootfs.img` 绑定同一个根 UUID。构建时从 LineageOS 官方 Umi 发布源解析当时最新的 DTBO、验证大小与官方 SHA-256，并用本次装配的 DTB 保护性检查全部 overlay；任一步失败都不出包。构建和 CI 不写真机。

## 安装前

1. 确认为已解锁的小米 10（Umi）CSOT，已有该机的恢复方案和必要备份。**本次必须明确授权覆盖 `dtbo`、`userdata`、`boot`；写入 `userdata` 会覆盖原系统与数据。**
2. Linux 用 `sha256sum -c SHA256SUMS`，macOS 用 `shasum -a 256 -c SHA256SUMS`，Windows 用 `Get-FileHash -Algorithm SHA256` 逐项比对。核对 `lineage-dtbo.json` 的机型、发布日期、大小和官方摘要。不要在刷机时换用未通过本包校验的 DTBO。
3. 用 `fastboot devices` 确认目标唯一，将 `SERIAL` 设为目标序列号。确认 `product=umi`、设备已解锁，核对 `dtbo`、`userdata`、`boot` 的分区容量与镜像大小（Linux/macOS `wc -c dtbo.img boot.img rootfs.img`；Windows `Get-Item` 的 `Length`）。如果设备公布了下载上限，记录它；若需要稀疏分片，按该上限选择受支持的 `fastboot -S` 大小，不按固定分片数验收。

```bash
fastboot -s "$SERIAL" getvar product
fastboot -s "$SERIAL" getvar unlocked
fastboot -s "$SERIAL" getvar partition-size:dtbo
fastboot -s "$SERIAL" getvar partition-size:userdata
fastboot -s "$SERIAL" getvar partition-size:boot
fastboot -s "$SERIAL" getvar max-download-size
```

## 写入并启动（不做 RAM 探针）

完整包的默认安装顺序为 `dtbo → userdata → boot → reboot`，每一步完整成功后才继续。安装使用**随包 DTBO**，不以读回旧 DTBO、旧摘要或旧活动索引为前置条件。不要刷 LineageOS 的 `boot.img`、`recovery.img` 或 `vbmeta.img`。没有覆盖授权就不执行这条流程；不支持读回也不等于 DTBO 缺失。

`rootfs.img` 通常远大于 fastboot 的 `max-download-size`。**不要直接用 `-S` 刷 raw 镜像**：当镜像小于目标分区时，fastboot 会在分片前执行 AVB footer 拷贝，把整个 raw 镜像读入内存；多 GiB 镜像会以 `fastboot: error: Failed reading from userdata` 失败，`-S` 的大小不影响这一步。先把 raw 镜像转成 Android sparse 镜像（`img2simg`，Debian/Ubuntu 包 `android-sdk-libsparse-utils`；macOS 可在 Linux VM 中执行，或使用仓库脚本）：

```bash
bash make-fnnas/qualcomm/sm8250/scripts/make-sparse-image.sh rootfs.img
sha256sum rootfs.simg   # 单独记录；与 rootfs.img 的摘要不同
```

sparse 镜像的 chunk 默认不超过 64 MiB，fastboot 会按 `max-download-size` 自行分片，刷写时不要再传 `-S`：

```bash
fastboot -s "$SERIAL" flash dtbo dtbo.img &&
  fastboot -s "$SERIAL" flash userdata rootfs.simg &&
  fastboot -s "$SERIAL" flash boot boot.img &&
  fastboot -s "$SERIAL" reboot
```

用 `tee` 记录 fastboot 日志时加 `set -o pipefail`，否则 `tee` 的退出码会掩盖 fastboot 的失败。stock DTBO 档位跳过 `dtbo` 写入，只写 `userdata` 和 `boot`。

PowerShell 可逐步执行相同命令（用 `$serial` 保存序列号）；每次检查 `$LASTEXITCODE`、全部分片的写入结果和 Fastboot 日志，任何失败立即停止。记录目标序列号、前置检查、各分区摘要、各分片写入结果及重启结果。旧的显式读回调试包只有 `stock-dtbo.txt`，不是默认完整包；仅在另行核对同机已安装摘要与活动索引后保留现有 DTBO，跳过写 `dtbo` 的步骤。RAM 探针保留给需要它的独立诊断。

## 验收 fnOS

- **内核日志。** 冻结音频的发布 DTB 不应再探测 `/audio-codec` 或两颗 CS35L41，journal 中不应出现 `supply VA not found`、`Subsystem ID not found` 或 `mbhc-buttons-vthreshold-microvolt`。PCIe 主机应在链路训练前打印 `early WLAN power-on: pwrseq_power_on -> 0`，随后 ath11k 端点正常枚举；若该行是 `pwrseq unavailable`，记录完整原因并确认 `Device not found` 是否随之消失。`ufshcd-qcom ... vdd-hba-supply` 仍是信息级提示，不据此判定 UFS 失败。
- **首启与 USB。** 电脑应同时发现 NCM 网卡和 ACM 串口。串口不用输入即可捕获完整 `UMI_BOOTLOG/1` 摘要，不应有 getty 或 shell。调试镜像在采集器连接时还应回放本次 journal 并跟随新记录，重连应能重新读到启动记录。记录内核、根文件系统、DTBO 活动索引及 USB 地址。摘要中的 `dtbo_sha256=unavailable` 表示运行时未取得读回摘要；单独保留已验证的随包摘要和 Fastboot 写入证据，不冒充读回，也不把该值当成串口失效。USB DHCP 应分配 `172.16.42.2/24`，不下发默认网关或 DNS。在 <http://172.16.42.1:5666> 创建管理员账号并登录。仅 DHCP 失败时，在已识别的 USB 网卡上临时手配地址并单独记录。
- **日志与存储。** 如果容量异常或出现报错，先不要重启、初始化、扩容或改分区。网页登录后的事件日志和 USB 摘要都不能代替内核与系统 journal。通过本地 USB 网络上的 SSH 登录管理员会话，用 `sudo bash collect-boot-evidence.sh 0` 将**完整内核 journal、系统 journal、dmesg、warning 以上日志、失败服务和只读 GPT**收集到电脑。`-1` 或 Boot ID 可选择保留的历史启动；块设备、dmesg 和服务状态始终是采集当时的现场。保留 boot ID、设备时间和单调启动时间；看到 `[collection failed: …]` 要核对具体缺失段。若系统没有启动到 journald/SSH，使用恢复路径检查已有的 pstore/持久 journal，不把缺失日志当成没有错误。对照块设备与分区容量、SCSI LUN、根挂载、Btrfs 实际容量和向导候选；匹配型号不能证明小容量设备可安全用作数据盘。只在获准使用、已核对节点的独立测试盘上做读写。原始日志留在本地，外发前审查并脱敏。
- **重启与恢复。** 从已安装的 fnOS 请求进入 Fastboot，确认目标设备成功枚举，再重启回同一套 fnOS 并复查登录和存储。保留启动日志、镜像与内核包摘要、源提交和 Linux 提交；只有使用 CI 时才记录 Run ID 与 Attempt。分别记录内核、fnOS 用户态和 OTA 的实际验收结果。

系统盘容量划分参见 [Umi 存储布局](umi-storage-layout.md)。在已切分的 64 GiB 布局上，原生镜像首次启动时自动将根 Btrfs 扩至现有分区边界。

### 蓝牙控制器与出厂地址

`hci0` 和 `QCA setup on UART is completed` 只能确认传输和固件加载。用 `sudo btmgmt --index 0 config` 检查控制器状态。若仅缺 `public-address`，先从该台设备的原厂系统或可信备份核对其公用蓝牙地址。蓝牙与 Wi-Fi 的地址需分别核对。

原生 Umi 镜像提供 `umi-bluetooth-address@.service`。镜像通过 dpkg 安装固定摘要的 Debian Bookworm ARM64 BlueZ 包。在设备上将核实的公用地址写成单行 ASCII 文本，再执行下列命令。输入文件应放在私有目录中。导入会以 `0600` 创建 `/etc/umi-bluetooth-address`，已有不同地址时会保留原文件并报错。后续启动由内部 QCA6390 的 udev 事件触发服务。 地址文件只在已安装的设备上配置。通用镜像组装和成品校验都会检查该文件是否存在。自动读取出厂地址的来源待真机验证。

```bash
sudo /usr/local/libexec/umi-bluetooth-address --import-address /root/verified-umi-bt-address.txt
sudo systemctl start umi-bluetooth-address@hci0.service
```

示例中的 `hci0` 应替换为本机内部控制器的索引。可从原厂 Android 的设备信息或同一台设备的可信备份取得地址。如果备份格式为二进制，先用相应来源确认解码方式，再提供文本。

分别检查 `btmgmt info` 回读地址和 `bluetoothctl show` 的控制器状态，再实际扫描、配对、连接测试设备并重启复测。2026-12-01 的真机 `6.18.66-csot90-sm8250` 已确认 BlueZ 运行且控制器仅缺公用地址。2026-12-02 的 OTA 重启日志显示 `ConditionPathExists=/etc/umi-bluetooth-address` 未满足。该设备的出厂地址和实际配对仍待确认。

### 原生 fnOS OTA 后检查

2026-12-02 的测试机由 fnOS 1.1.31 升到 1.2.1202。官方内核包 `6.18.18.c1276-trim` 安装完成后，实际启动版本仍是 `6.18.66-csot90-sm8250`。后续验收需同时核对 dpkg、`uname -r`、启动分区回读和运行内核的模块清单。

厂商升级会重建扩容服务并恢复部分模块请求。原生 Umi 的 `resize-rootfs.service.d/90-umi-layout.conf` 在存在 Umi 布局标记时跳过厂商扩容单元。已有安装机可运行 `sudo /usr/local/libexec/umi-reconcile-module-loads` 查看镜像策略涉及的文件是否发生变化，再用 `sudo /usr/local/libexec/umi-reconcile-module-loads --apply` 修复已知的模块请求。遇到整份列表与原策略不符时先检查差异。

Docker 在升级前一次启动成功，随后管理器记录 `No data root, stop docker service`。升级后 Web 界面也显示存储路径未设置。在 Docker 概览选用现有的「存储空间 1」后，2026-12-02 11:37:36 串口记录 `Started docker.service`，Web 网络页列出 `none`、`host`、`bridge`。如配置卷后仍失败，用 `sudo bash collect-boot-evidence.sh 0` 收集 `ExecStartPre`、退出状态和对应 journal。

### 原生 ARM64 网页下载权限

在网页上传独立测试文件，记录本机 SHA-256；用同一普通账号先通过 SSH 读回，再用网页下载并在电脑上单独校验。重启后再核对文件、存储卷 UUID 和下载字节。网页列表能看到文件、SSH 能读取文件，都不等同于网页下载成功。

2026-12-01 的真机短时跟踪确认，厂商 ARM64 `multiple-downloads` 用旧 `faccessat` 传入 fnOS 权限查询选择器 `-0x5452` 和 `MAY_READ`，原内核在文件描述符解析阶段返回 `EBADF`。发布档位单独接入这个选择器，转发给 `faccessat2` 使用的同一 ACL 检查器，保留调用者权限、路径及组参数校验；不拦截其他 fd，不移植其他私有操作，也无需修改卷 ACL。在隔离的 ARM64 虚拟机上挂载测试用 Btrfs (`-o trimacl`)，以 root 运行 `scripts/tests/probe_umi_legacy_trim_access.py /run/volume`，验证允许、拒绝、非法参数、非特权用户不能代查与普通访问。该测试不能代替设备网页下载。
