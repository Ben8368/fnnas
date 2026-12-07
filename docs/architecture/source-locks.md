# Source locks and provenance

| Input | Pin and source | Licensing / use |
| --- | --- | --- |
| Linux Stable | [Resolver](../../platforms/qualcomm/sm8250/kernel/source.sh) uses final upstream 6.18.y tags and peeled commits; historical pin `f45ed76d6791cf72ff1265ee93511175bbbc2f18` (6.18.60) | GPL-2.0-only Linux, with Linux per-file exceptions; exact selected commit logged |
| Historical Android donor | Same lock pins `misaka-link/umi-linux` `v2026-09-27` asset by archived SHA-256, not a moving branch | GPL Linux/DTS baseline; do not assume bundled third-party material is redistributable |
| Armbian and TRIM snapshots | [Vendored source directory](../../platforms/qualcomm/sm8250/sources), imported Armbian `34f492406aed63269c88a5e0063cbac6a029e6a3` and `CharlesGool/fnOS-cust-kernel` at `6e24d88179117e46c78ce3023b793f3f2b93b444`, including patch series | GPL and file-level notices; audit and retain corresponding source |
| MiSeed display and lab | [Revision pins](../../platforms/qualcomm/sm8250/sources/display-source-revisions.txt); checked-in 60 Hz, 90 Hz and lab snapshots | Mixed AGPL/GPL/BSD; original files and identifiers remain authoritative |
| Umi EDK2 | [Source and submodule lock](../../boot/loaders/edk2/source-lock.json), `reAAAq/uefi-umi` at `48bc41218c480519bfd299c22205f44e418df9d0` | BSD-2-Clause-Patent upstream, submodule licenses still apply; fetched separately |
| Official fnOS archive | [1253 archive lock](../../distributions/fnos/sources/fnos-upstream.lock), byte count and SHA-256 | Official ARM64 userspace; legacy public FnNAS release is an archive mirror only, not a source or workflow dependency. Equivalent local archived bytes work offline. No verified replacement endpoint was adopted. |
| Signed fnOS pointers | `fnos-arm64.lock` is historical pending verified digest; `fnos-arm64-uefi-iso.lock` is separately audited recovery media, not the native image donor | Do not publish signed URL queries or vendor payloads |
| OpenZFS and FFmpeg | [OpenZFS 2.4.1 pin](../../tools/build/build-openzfs.sh) and [FFmpeg n8.1 pin](../../devices/xiaomi/umi/userspace/ffmpeg/build-mediasrv-venus.sh) record fixed archives and SHA-256 | Optional components; review source and redistribution obligations separately |
| Vendor firmware and DTBO | Privately supplied stock firmware archive or device-appropriate DTBO preflight; hash in build evidence; no binaries imported by migration | Xiaomi/Qualcomm and other per-component terms |

CI attaches build inputs and logs where permitted; exact Actions SHAs are in each workflow. Copy final kernel build log, compiler identity, `kernel-source.tsv`, patch manifests, `.config`, DTB/Image checksums, profile and package `SHA256SUMS` together. Keep per-file SPDX and [NOTICE](../../NOTICE.md) with source distribution. A branch tip, an unsigned URL, a display ID, or a successful CI badge alone is not a source lock.
