#!/usr/bin/env bash
set -euo pipefail
scripts=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/scripts" && pwd)
repo=$(cd -- "$scripts/../../.." && pwd)

case "${1:-}" in
    inspect)
        shift
        exec bash "$scripts/inspect-base.sh" "$@"
        ;;
    extract)
        shift
        exec bash "$scripts/extract-rootfs.sh" "$@"
        ;;
    download)
        shift
        exec bash "$scripts/download-base.sh" "$@"
        ;;
    kernel)
        shift
        exec "${FNOS_PYTHON:-python3}" "$repo/tools/build/kernel-release.py" "$@"
        ;;
    boot)
        shift
        exec bash "$scripts/build-released-boot.sh" "$@"
        ;;
    overlay)
        shift
        exec bash "$scripts/apply-files.sh" "$@"
        ;;
    native)
        shift
        exec bash "$scripts/build-native.sh" "$@"
        ;;
    native-debug)
        shift
        exec bash "$scripts/build-native.sh" --debug "$@"
        ;;
    native-local-debug)
        shift
        exec bash "$scripts/build-native.sh" --local-debug "$@"
        ;;
    native-acceptance)
        shift
        exec bash "$scripts/build-acceptance.sh" "$@"
        ;;
    build)
        shift
        exec bash "$scripts/build-image.sh" "$@"
        ;;
    -h|--help|'')
        printf 'Usage: ./distributions/fnos/fnos.sh {inspect|download|extract|kernel|overlay|boot|build|native|native-debug|native-local-debug|native-acceptance} --help\n'
        ;;
    *)
        printf 'Unknown Xiaomi Umi image command: %s\n' "$1" >&2
        exit 2
        ;;
esac
