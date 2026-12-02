# RootFS 文件层

`renas -b xiaomi-umi overlay` 按 `platform-files/qualcomm/sm8250/rootfs/` →
`different-files/xiaomi-umi/rootfs/` 的顺序，将 `make-fnnas/fnnas-files/` 中的对应文件复制到暂存根目录。
目前没有 Umi 与原有平台共用的覆盖文件。

现有 Umi 文件由 Debian 基线构建选用。接入官方 fnOS 时逐项确认登录、SSH、
网络和 systemd 的兼容性，再将核准的文件安装到目标镜像。

影视转码修复不是通用静态 overlay：原生 `native` 镜像构建可通过
`UMI_MEDIASRV_FFMPEG_ARCHIVE=/path/to/ffmpeg-n8.1.tar.gz` 选择性集成。构建脚本
只接受固定 SHA-256 的 FFmpeg n8.1 源码归档，交叉编译
`mediasrv-venus.so` 到 `/usr/local/lib/umi-media-venus/`，并写入
`mediasrv.service.d/90-umi-venus-h264.conf`。该 drop-in 只影响媒体服务，兼容库
仅对匹配的 `libavcodec.so.62` ABI 执行修复；其他 ABI 保持原行为。未设置该环境变量
时镜像不带库，也不启用 drop-in。输出镜像会记录库 SHA-256 与构建日志。

构建主机需提供 `aarch64-linux-gnu-gcc` / `objdump` 交叉工具链。完成后应先做
镜像只读审计，再在设备上分别验证服务启动、HLS/网页播放及软件回退路径；
目前完整长片、拖动和 360p 回归未通过前，不应把镜像称为完整验收版。
