# Pre-migration audit

- Baseline: `7d9aa60aabb050ba55fc054d5582b9a45e1998a3`, clean `codex/qualcomm-sm8250` checkout.
- Local `main`, `origin/main`, and `upstream/main` refs were all `9b1410b61e9f3a5441a1befa42831f4f732ae278` before migration. No fetch, sync, remote configuration change, or push is needed.
- The root composite action, `renas`, `rekernel`, board registry and generic workflows coupled the port to the inherited build tree. Native installation scripts used the Umi overlay in that tree, but did not need other boards’ assets. The former SM8250 platform overlay had only a placeholder README.
- Kernel source selection, pinned historical boot donor, Armbian patch policy and CSOT staging already run without a mounted fnOS rootfs. TRIM and OpenZFS are optional downstream kernel/package compatibility components, not donor extraction.
- ABL uses the pinned CSOT baseline and stock/Lineage DTBO preflight. EDK2 has its own immutable source/submodule lock and experimental firmware/profile modules; neither path should require the other to build (the EDK2 Android envelope reuses ABL format assets).
- Native fnOS uses the official-image lock and a separate, read-only donor audit, not a community Debian image. Promotion coupled candidate checks and release lookup to the former fork and branch.
- Preserve all port snapshots, patch bytes, physical evidence and tracked local historical digests; never write to or connect to a device for this migration. The initial lightweight WSL distro lacked `patch`; repeat the baseline on full Ubuntu. See the final report for status and logs.
- Preserve each moved file’s original mode, SPDX and license notices. The baseline notice inventories Linux/Armbian, misaka-link, colorgarden, EDK2 and downstream optional components. History retains the removed non-Qualcomm tooling and its licenses.
