#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail

if (( EUID != 0 )); then
    echo 'Run as root on the installed Umi fnOS system.' >&2
    exit 1
fi
if ! grep -zFxq 'xiaomi,umi' /proc/device-tree/compatible &&
   ! grep -zFxq 'Qualcomm Technologies, Inc. xiaomi umi' /proc/device-tree/model; then
    echo 'This test requires an installed Xiaomi Umi.' >&2
    exit 1
fi

pid=$(systemctl show mediasrv.service --property=MainPID --value)
if [[ ! $pid =~ ^[1-9][0-9]*$ || ! -r /proc/$pid/environ ]]; then
    echo 'mediasrv.service has no running process to test.' >&2
    exit 1
fi
media_env=()
while IFS= read -r -d '' entry; do
    case ${entry%%=*} in
        LD_PRELOAD|LD_LIBRARY_PATH|OCL_ICD_VENDORS|OPENCL_VENDOR_PATH|RUSTICL_ENABLE|POCL_MAX_PTHREAD_COUNT)
            media_env+=("$entry") ;;
    esac
done < "/proc/$pid/environ"

work=$(mktemp -d /run/umi-media-opencl-check.XXXXXXXX)
trap 'rm -f -- "$work/output.h264" "$work/video.m3u8" "$work"/segment-*.ts "$work/ffmpeg.log"; rmdir -- "$work"' EXIT
ffmpeg=/usr/trim/lib/mediasrv/ffmpeg
run=(nsenter --target "$pid" --mount -- env -u LD_PRELOAD -u LD_LIBRARY_PATH -u OCL_ICD_VENDORS
     -u OPENCL_VENDOR_PATH -u RUSTICL_ENABLE -u POCL_MAX_PTHREAD_COUNT "${media_env[@]}" timeout 45 "$ffmpeg")
# NV12 has an interleaved chroma plane. A yuv420p OpenCL round trip can
# succeed on providers that cannot allocate the image required for NV12.
if ! "${run[@]}" -y -hide_banner -nostdin -loglevel verbose \
    -init_hw_device opencl=umi:0.0 -filter_hw_device umi \
    -f lavfi -i testsrc2=size=640x360:rate=24 \
    -vf 'format=nv12,hwupload,hwdownload,format=nv12' \
    -c:v h264_v4l2m2m -frames:v 16 -f h264 "$work/output.h264" > "$work/ffmpeg.log" 2>&1; then
    cat "$work/ffmpeg.log" >&2
    exit 1
fi
grep -E '\[OpenCL |qcom-venus|umi-media-venus|frames encoded' "$work/ffmpeg.log"
grep -q "driver 'qcom-venus'" "$work/ffmpeg.log"
test -s "$work/output.h264"
frames=$("${run[@]}" -hide_banner -nostdin -loglevel error -xerror -progress pipe:1 \
    -f h264 -i "$work/output.h264" -f null - | awk -F= '$1 == "frame" { n = $2 } END { print n }')
if [[ $frames != 16 ]]; then
    echo "Expected 16 decoded frames, got ${frames:-none}." >&2
    exit 1
fi
printf 'OpenCL NV12 and Venus elementary stream verified, %s decoded frames.\n' "$frames"

# A valid elementary stream can still contain packet timestamps that the
# HLS muxer rejects. Treat a non-monotonic DTS as a failure.
if ! "${run[@]}" -hide_banner -nostdin -loglevel verbose -xerror \
    -init_hw_device opencl=umi:0.0 -filter_hw_device umi \
    -f lavfi -i testsrc2=size=640x360:rate=24:duration=0.667 \
    -f lavfi -i sine=frequency=440:sample_rate=48000:duration=0.667 \
    -vf 'format=nv12,hwupload,hwdownload,format=nv12' \
    -c:v h264_v4l2m2m -frames:v 16 -c:a aac -f hls -hls_list_size 0 \
    -hls_segment_filename "$work/segment-%05d.ts" "$work/video.m3u8" > "$work/ffmpeg.log" 2>&1; then
    cat "$work/ffmpeg.log" >&2
    exit 1
fi
grep -q "driver 'qcom-venus'" "$work/ffmpeg.log"
test -s "$work/segment-00000.ts"
frames=$("${run[@]}" -hide_banner -nostdin -loglevel error -xerror -progress pipe:1 \
    -i "$work/video.m3u8" -map 0:v:0 -map 0:a:0 -f null - | awk -F= '$1 == "frame" { n = $2 } END { print n }')
if [[ $frames != 16 ]]; then
    echo "Expected 16 HLS decoded frames, got ${frames:-none}." >&2
    exit 1
fi
printf 'HLS output verified, %s decoded frames.\n' "$frames"
