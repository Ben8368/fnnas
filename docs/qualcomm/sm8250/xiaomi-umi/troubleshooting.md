# 小米 10（Umi）故障排查

本文面向当前原生 fnOS。

| 现象 | 先检查 | 处理 |
|---|---|---|
| 开机后直接回 Fastboot | `fastboot getvar product`、本次刷写日志和三个镜像摘要 | 常见原因是镜像不配套、DTBO/DTB overlay 校验失败或写入中断。停止反复刷写，按 [`flash-acceptance.md`](../../../../make-fnnas/qualcomm/sm8250/docs/flash-acceptance.md) 重新核对目标、容量、摘要和写入顺序。 |
| 无 USB 网卡和串口 | 是否使用数据线、设备是否进入 Fastboot、电脑设备管理器/`dmesg` 是否出现 USB 重枚举 | 换可靠数据线和端口；若设备停在 Fastboot，先保留现场。NCM 未枚举时手配 IP 无效。需要保留 Android 的诊断改用 [RAM 探针](./ram-probe.md)。 |
| ACM 有日志，NCM 没网络 | 启动帧中的 NCM 状态、电脑是否取得 `172.16.42.2/24` | NCM 已识别但 DHCP 失败时，只给 USB 网卡临时设置 `172.16.42.2/24`，不设网关和 DNS；收集 ACM 和 journal。 |
| WebUI 打不开 | `ping 172.16.42.1`，再访问 `http://172.16.42.1:5666` | 先排除电脑地址和代理问题；网络通但 5666 不通时，采集失败服务和完整 journal，不要立即重刷。 |
| WiFi 不工作 | WebUI 网络状态、`ip -br link`、`lspci -nn`、ath11k journal | 区分无线端点未枚举、固件失败和凭据错误。USB NCM 可用时先保留日志；不要把早期一次 PCIe link 提示单独判为故障。 |
| 屏幕黑或灰 | USB 启动摘要、WebUI、DRM/背光 journal | 当前原生 CSOT 构建预期有原生显示；黑屏不是正常验收结果。保留日志并核对 profile、DTBO 活动索引和面板。 |
| 重启后存储容量异常 | `lsblk`、`findmnt`、Btrfs 容量和只读 GPT | 停止初始化、扩容和建卷，先按存储布局文档采集证据。辅助 UFS LUN 不是数据盘。 |
| OTA 后服务异常 | `uname -r`、dpkg 状态、模块、失败服务和前后快照 | 目前只观察过 `1.1.31 → 1.2.1202` 混合包。按 [原生 OTA](./native-ota.md) 分开核对内核、用户态、存储和恢复。 |

真机已确认但尚未解决的问题见 [`known-issues.md`](../../../../make-fnnas/qualcomm/sm8250/docs/known-issues.md)。需要保留 Android、隔离判断内核和显示时，使用 [RAM 探针](./ram-probe.md)，不要先刷分区。
