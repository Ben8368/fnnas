# OTA 真机证据摘要（2026-12-02）

设备：小米 10（Umi）。更新：fnOS 1.1.31 → 1.2.1202。升级前用户确认测试机用户存储为空白。

## 结果

- 飞牛 WebUI 更新完成并自动重启；更新后 fnOS 显示 1.2.1202，系统到达 `multi-user.target`，WebUI 恢复。
- OTA 清单包含官方 `linux-image-6.18.18.c1276-trim` 及匹配模块、头文件和固件。更新日志报告可见包事务成功。
- 重启后实际运行内核仍为 `6.18.66-csot90-sm8250`。本次结果只证明该版本组合的 fnOS 用户态 OTA 后继续启动 Umi 内核；不证明官方内核在 Umi 上可启动，也不证明内核 OTA 已受支持。
- 更新后检测到空白存储卷和 ACL 转换事件；没有验证非空卷数据、用户 ACL、回收站或恢复流程。Docker 在后续跟进中启动成功，容器持久性未测。
- OTA 后 Boot/DTBO 摘要的跟进记录有限；不能据此推广到其他 fnOS 版本或镜像组合。

## 外部原始证据归档

完整串口、journal、网页事件、现场采集、构建产物和日志保存在 Git 工作区外的独立归档 `D:\fnnas-evidence-archive\` 的对应日期目录中，不纳入 Git。该路径仅是归档设备上的位置；公开分发前应另行脱敏。以下摘要只校验所列原始文件，未对归档目录中其他文件作完整性声明。

| 原始文件 | SHA-256 |
| --- | --- |
| `umi-ota-live-20261202-095055/after-confirm.log` | `60d04e96e49650cd8526b537a7e87699d0bbd94f238ffa5f245194ed411bb613` |
| `umi-ota-live-20261202-095055/kernel-complete.log` | `85be90421756e2b714aac7e0cb78b13964bbbbf48e7931e5dc4f2c4469e5cce4` |
| `umi-ota-reboot-20261202-101245/system.log` | `413d908801b09ae4ca93c1661ee6bd517327b5f05a55ad085e51eaf19324c164` |
| `umi-ota-reboot-20261202-101245/kernel.log` | `f97b6999ecd8f172226e827c2dde894a615fdb778ef61cdf88e3ad716b07895f` |
| `umi-ota-followup-20261202/真机跟进.md` | `60774a5f2bfd13a0b55b6daaad1390321effc6f2563fd76bc5f790d36bc619be8` |

此摘要与原始记录的范围有限。完整验收仍需非空数据卷、ACL、应用数据和恢复演练，并记录 OTA 包字节及签名、内核模块和固件清单、安装调用链及重启前后的启动分区实读证据。
