# 贡献指南

先读 [FnNAS 主文档](../../../../../README.cn.md)、[小米 10 适配](README.md)、[构建指南](build.md)和[许可与出处](../../../../../NOTICE.md)。

## 本地检查

在 Ubuntu 或 WSL 的 Bash 中，从仓库根目录运行：

```bash
sudo apt-get update
sudo apt-get install -y python3 device-tree-compiler
bash make-fnnas/qualcomm/sm8250/scripts/ci-check.sh
```

Windows 或 macOS 可单独运行 Boot 工具测试：

```bash
python -B -m unittest discover -v \
  -s make-fnnas/qualcomm/sm8250/boot/abl-android-v2/tests
```

依赖 DTC 的用例会在缺少 `dtc` 时跳过。修改官方底包审计时，在具备 `python3-guestfs`、`btrfs-progs` 和可读内核镜像的 Linux 上运行：

```bash
FNOS_PYTHON=/usr/bin/python3 /usr/bin/python3 -B -m unittest discover -v \
  -s make-fnnas/qualcomm/sm8250/scripts/tests
```

涉及 Boot、内核或设备树时，记录 profile、Linux 版本、源码 SHA、包摘要和实际验证范围。保留 Android 的内核诊断按 [RAM 探针](ram-probe.md)执行；完整原生镜像按[构建指南](build.md)和随包 `FLASH.md` 验收。

## 分支与 PR 拆分

`main` 只与 `upstream/main` 快进同步。日常开发位于 `codex/qualcomm-sm8250` 或功能分支。向上游提交时，从干净的 `upstream/main` 或已接受的前置 PR 创建主题分支，按以下边界拆分：

1. `pr/qualcomm-routing`：通用参数和 Action 路由。
2. `pr/qualcomm-base-audit`：官方底包的只读解析与审计。
3. `pr/qualcomm-sm8250`：板级文件、内核和 ABL。

Fork CI、发布门禁和历史验证日志留在开发仓库，不作为通用上游功能。不要把整个开发分支作为一个 PR；通用路由、原生镜像管线、板级支持和下游证据应保持为可独立审查的提交。

提交标题使用 Conventional Commits，例如：

```text
fix(display): preserve CSOT backlight state
ci: validate device tree fixtures
docs: clarify USB boot log
```

PR 说明应列出目的、影响的构建档位、执行过的命令和结果，以及仍待验证的项目。日志提交前移除设备序列号、账号、密钥和其他个人标识。

## 许可与分发边界

- 签名 URL、专有 fnOS 用户态、DTBO、固件、设备分区备份和历史 Debian 成品不得混入上游源码 PR。
- Armbian 补丁保留原作者、SPDX 和随附 GPL 文本；本地适配单独记录。
- MiSeed 快照同时含 GPL-2.0-only 驱动和独立 AGPL-3.0-only 工具/救援程序。逐文件核对拷贝与生成内容，不把 AGPL-only C 并入 GPL-2.0-only 内核。
- `apply_display_port.py` 是独立构建工具，不能据此推断其生成内容或整份快照可以重许可。
- 发布内核前核对对应源码、配置、逐文件 SPDX、版权归属和源码提供义务；底包、GPU 与无线固件按各自厂商条款处理。

引用第三方代码或硬件资料时保留版权与许可证，并更新根目录 [NOTICE](../../../../../NOTICE.md)。仓库许可证见 [LICENSE](../../../../../LICENSE)。
