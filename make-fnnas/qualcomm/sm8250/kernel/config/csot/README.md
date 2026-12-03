# CSOT native display

Release builds include native display by default. `CSOT_REFRESH=90` (default) and `60` select separate fixed-mode kernels at build time. The exact source trees used for each profile are checked into [`sources/`](../../../sources/), so clean builds need no network access for display code. The lab profile adds the separate `board-lab/` source snapshot. See the [Umi build guide](../../../../../../docs/qualcomm/sm8250/xiaomi-umi/build.md) and checked-in `sources/*/SOURCE.txt` notices.

| Mode | Locked source revision | Hardware result |
|---|---|---|
| 60 Hz | `3263cff0483f9cfa66c5ac693d759b4c7a6710d2` | Visible landscape console; standard backlight control. |
| 90 Hz | `774c0a40b65d5f240fc69cd02f797e0a9196fcbb` | 1080×2340 mode, GPIO50 high; earlier callback sample averaged 89.846 Hz. |

Both builds use Linux `f45ed76d6791cf72ff1265ee93511175bbbc2f18` and the checked-in panel, binding, DCS/DSC commands and display staging tools. The staged driver sends two-byte brightness values most significant byte first, as specified in the CSOT vendor device tree. The source includes MDSS reset handling, clock handoff, UBWC root matching and the MSM fbdev system-memory fix. The DT imports the native DSI graph, RPMh supplies, framebuffer, splash and DFPS regions. The build restores the pinned mainline DSI manager and removes Armbian's DSI refgen bindings. Per-file license and copyright notices are retained in the source tree.

The fnOS boot header uses the native display command line including `fbcon=font:TER16x32,rotate:3`, with fnOS root UUID and storage arguments. Early userspace and the rootfs use the standard CSOT backlight device at the startup level `1500/2047`. The release keeps the Wi-Fi, GPU and Venus board support and packages a CSOT image for the selected rate.

On 2026-11-25 the previous fnOS 90 Hz image showed a black screen on CSOT 0B / DTBO 11 despite framebuffer samples, an active DRM mode and a 45.234 Hz callback. The matching umi-mainline 6.18.60 reference initialized native DRM and measured 89.828 Hz command-mode callbacks. [umi-mainline acceptance](https://github.com/Ben8368/umi-mainline/blob/73c86bf/docs/TESTLOG.md#pr-2-csot-90-hz)

## fnOS RAM boot on 2026-11-25

Both profiles booted over Fastboot on CSOT 0B / DTBO index 11. Each showed visible landscape text at 146×33, used `msmdrmfb` on DSI-1, and returned to Android. The phone's partitions were left intact. The ext4 release rootfs was checked offline.

| Profile | Active DRM mode | Native console | Panel and callback evidence |
|---|---|---|---|
| 60 Hz | 1080×2340 @ 60 Hz, 235655 kHz | 8.75 s; the backlight device reported 1500/2047 at 10.79 s | DSC and all 59 DCS commands completed. The DRM callback sampler timed out. |
| 90 Hz | 1080×2340 @ 90 Hz, 235788 kHz | 8.95 s; visible text around the 10 s log lines | 90 Hz DCS timing programmed and GPIO50 selected. 91 DRM callbacks averaged 89.801 Hz with zero gaps. |

There was a brief black interval before the native console became visible. Physical scan frequency was not measured.

## Optional board lab (not a release image)

`CSOT_LAB=1` adds wired power and NFC bring-up into `csot-out`; release assembly rejects this kernel. Do not pair it with release rootfs power services. Wireless RX support is available only through the opt-in `CSOT_RX_PROFILE` lab profiles; it defaults to `off`. See [wireless RX status and profiles](WIRELESS-RX.md).

**Fixed PD:** TCPM selects standard sink PDOs; the PM8150B switch charger owns input limits and FG telemetry. This board profile intentionally removes the source PDO and OTG. Target-level qualification and thermal recovery remain open. Before any RAM boot, qualify the ABL overlay against this specific DTB, the root identity and the target rootfs services. Rollback is the unmodified release kernel/DTB/rootfs set.

**Wired PPS:** the BQ25970 is on I²C15, address `0x66` with GPIO68 IRQ. SMB5 and the pump share an exclusive board owner. The pinned DTS supplies limits, sensors, cooling maps and sink APDO; missing protections are not filled in with defaults. fnOS IRQ, protection injection, temperature scale and bypass hysteresis need separate verification.

**Charge watchdog:** the PPS driver already includes the BQ 30 s hardware timer; no independent userspace petter or disable switch is added. A host C regression must pass before building: a latched, read-to-clear timeout must surface as `-ETIME`. This is not the SMB5 bark interrupt or the system watchdog. Expiry/stop and recovery on the target remain untested.

**NFC:** SN100T on I²C1 `0x28`, using Linux NFC/NCI (no `/dev/nq-nci`). The source device discovered a physical MIFARE card, closed and reopened (`2026-11-19-umi-nfc-init-retry.md`). Keep shared VEN asserted on close; no eSE/MIFARE-key operations, NDEF or suspend/wakeup claim.

**横屏启动日志（CSOT 60/90 Hz）**使用逆时针 90° 和 16×32 字体。用 `cat /proc/cmdline` 核对 `fbcon=font:TER16x32,rotate:3`，用 `cat /sys/class/graphics/fbcon/rotate` 确认当前旋转为 `3`。

### ST FTS touchscreen

The experimental local `csot-90-touch` profile adds an ST input driver to the native 90 Hz build. Touch reporting and display coexistence have not been verified on this implementation. The reference project reports that a single scan-on command may not produce events, while a scan off/on sequence has also caused a black display on its device. Both require investigation on the target.
It uses controller firmware already on the device and handles multitouch
coordinates without a firmware upload, flash commands, or a desktop payload.
The profile targets the CSOT panel with the ST FTS controller. Use it with the
usual `renas -b xiaomi-umi native ... --local-package ... --profile csot-90-touch`
assembly command and the package's Source SHA, Linux SHA and SHA-256. The
controlled release tool accepts the candidate through `fetch-local`.

```bash
UMI_KERNEL_VERSION=auto PACKAGE_UMI_KERNEL=true \
  bash make-fnnas/qualcomm/sm8250/scripts/ci-build.sh csot-90-touch "$NEW_WORK"
```

After authorized hardware installation, test `evtest` on `Umi ST FTS Touchscreen`
with single/multiple fingers, all edges, and sleep/resume. Confirm that the
screen stays lit during touch initialization and that taps still register after
ten minutes. Controller variants requiring new calibration data still need
hardware investigation.

The OTA provenance checker currently does not recognize csot-90-touch; OTA
verification and support for this local candidate remain pending.

### Internal audio

`csot-90-audio` is a separate local native candidate for the CSOT board. It
adds ADSP, stereo CS35L41 playback (top left, bottom right) and WCD9380
stereo microphone capture. USB-C analog headset support is not included.

Build with `ci-build.sh csot-90-audio`. Assemble via `renas -b xiaomi-umi
native ... --local-package ... --profile csot-90-audio`. The SHA-256-pinned
firmware tar must include stock Umi `adsp.mdt` and its required `adsp.bNN`
segments under `qcom/sm8250/xiaomi/umi/`, in addition to the normal firmware.
The assembler installs ALSA UCM only for this profile. Keep the firmware and
any image containing it local. No modem or EFS writes are needed.

After authorized installation and stock DTBO preflight, check ADSP and ALSA
card probe, low-volume left/right playback, separate microphone channels,
and playback/capture after suspend. OTA is not qualified.

## Integrated touch, audio and LTE/NR candidate

`csot-90-touch-audio-lte` combines ST FTS touch, internal audio and SDX55M
IPv4 cellular data on the CSOT 90 Hz native kernel. The modem firmware
controls LTE/NR network selection; the host data call does not force a radio
mode. For acceptance, `mi10-qmi nr-auto` can explicitly add NR to the current
mode preference until the next power cycle, preserving the existing RAT bits.
It does nothing if NR is already allowed and is never run automatically.
Build and assemble using the same local package flow and select this exact
profile. The digest-pinned input archive must include the ADSP firmware and the stock SDX55M files under
`qcom/sdx55m/`. Place the stock `image/modem_pr` under
`qcom/sdx55m/tftp/modem_pr/`. Kernel configuration keeps the base PCI entries
for other devices. The modem server reads EFS from the same device's UFS
partitions and stores replies under its private `/run` directory.

Start `umi-modem-data.service` to test packet data. This starts the QRTR
TFTP and Sahara services first. The data interface is `umiwwan0` and uses
IPv4 with fallback route metric 2500. A carrier-specific APN can be set as
`UMI_MODEM_APN` in `/etc/umi-modem-data.conf`. The services are installed
without boot enablement. `mi10-qmi network` reports the NAS registration,
radio technologies, the modem's read-only NR mode preference, and any LTE and
NR signal values supplied by the modem. `mi10-qmi info` also reports the mode
preference. Save these outputs with kernel and modem service logs when
checking 5G. “Allowed” is the modem's preference mask, not evidence of current
NR coverage or registration.

Hardware acceptance is still required. With a SIM and a subscribed plan, start
the modem and inspect its initial network preference:

```sh
systemctl start umi-modem.service
/usr/libexec/umi-modem/mi10-qmi info
```

If `nr5g_preference=not-allowed`, and the carrier plan/test permits NR mode
selection, stop the data session, run
`/usr/libexec/umi-modem/mi10-qmi nr-auto`, then start the data service again.
Verify registration, an IPv4 address, default route and traffic. Repeat in
confirmed NR coverage and record the preference, serving radio technology and
NR signal fields; distinguish NSA (LTE anchor plus NR) from NR-only service
using the carrier's device/network status. A missing NR signal field alone
does not prove that NR is disabled. Check Wi-Fi and USB NCM reachability,
repeat after a cold reboot, and verify whether `nr-auto` reverted. Voice and
SMS remain outside this profile.
