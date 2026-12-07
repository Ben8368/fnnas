# Contributing

Use a reviewable topic branch. Explain the affected layer (platform, device, boot, or distribution), source and patch pins, and license provenance. Keep functional changes separate from vendor snapshot imports or hardware evidence.

On Linux install Python 3.11+, PyYAML, a host C compiler, `patch`, Git and `device-tree-compiler`. Run `bash tools/verify/ci-check.sh`, then run the relevant builder or distribution regression. The optional guestfs tests need a bootable host appliance; run the [fixture workflow command](.github/workflows/build-fnos-image.yml) on a qualified Linux host. Record PASS, FAIL, BLOCKED or NOT RUN for applicable checks.

Do not upload vendor donor files, firmware, device identifiers or credentials. Any physical validation needs separate approval; report separately from host and CI tests. See [device acceptance](docs/device-acceptance.md), [architecture](docs/architecture/repository-layout.md) and [NOTICE](NOTICE.md).
