#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Inventory fnOS OTA kernel build inputs without installing any packages."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile


CONFIG = ('ARM64', 'MODULES', 'MODVERSIONS', 'MODULE_SIG', 'MODULE_SIG_FORCE',
          'MODULE_SIG_ALL', 'MODULE_SIG_HASH', 'EFI', 'EFI_STUB', 'CC_VERSION_TEXT')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def archive_files(deb, option, wanted, module_prefixes=()):
    # Stream regular members from dpkg-deb. Do not extract links or run scripts.
    files = {}
    module_count = 0
    with subprocess.Popen(['dpkg-deb', option, str(deb)], stdout=subprocess.PIPE) as proc:
        with proc.stdout as stream, tarfile.open(fileobj=stream, mode='r|') as archive:
            for member in archive:
                name = member.name.removeprefix('./')
                if (member.isfile() and member.size and name.startswith(module_prefixes)
                        and name.endswith(('.ko', '.ko.xz', '.ko.gz', '.ko.zst'))):
                    module_count += 1
                if member.isfile() and name in wanted:
                    if name in files or member.size > 64 * 1024 * 1024:
                        raise ValueError(f'ambiguous or oversized member: {name}')
                    files[name] = archive.extractfile(member).read()
            while stream.read(1024 * 1024):
                pass
        if proc.wait():
            raise ValueError(f'dpkg-deb could not read {deb.name}')
    return files, module_count


def config_values(data):
    values = dict.fromkeys(CONFIG)
    for line in data.decode().splitlines():
        match = re.fullmatch(r'CONFIG_(\w+)=(.*)|# CONFIG_(\w+) is not set', line)
        if match:
            key = match[1] or match[3]
            if key in values:
                values[key] = match[2] if match[1] else 'n'
    return values


def inspect_deb(deb, release, packages):
    name, version, arch = [subprocess.check_output(
        ['dpkg-deb', '-f', str(deb), field], text=True).strip()
        for field in ('Package', 'Version', 'Architecture')]
    if name not in packages or arch != 'arm64' or not version:
        raise ValueError(f'unexpected package {name} {version} {arch} for {release}')
    result = dict(package=name, version=version, architecture=arch, sha256=file_sha(deb))
    scripts, _ = archive_files(deb, '--ctrl-tarfile', {'postinst', 'postrm', 'preinst', 'prerm'})
    result['maintainer_scripts'] = {k: {'sha256': sha(v), 'kernel_hook_mentions': sorted(set(
        re.findall(r'/etc/kernel/[a-z]+\.d', v.decode(errors='replace'))))} for k, v in scripts.items()}
    header = f'usr/src/linux-headers-{release}'
    wanted = {'image': [f'boot/config-{release}'], 'modules': [], 'headers': [
        f'{header}/Module.symvers', f'{header}/include/config/kernel.release', f'{header}/Makefile']}
    role = packages[name]
    prefixes = (f'lib/modules/{release}/', f'usr/lib/modules/{release}/') if role == 'modules' else ()
    files, module_count = archive_files(deb, '--fsys-tarfile', wanted[role], prefixes)
    if role == 'modules':
        result['module_file_count'] = module_count
    result['members'] = {k: {'sha256': sha(v), 'size': len(v)} for k, v in files.items()}
    for path, data in files.items():
        if path.startswith('boot/config-'):
            result['config'] = config_values(data)
        elif path.endswith('/kernel.release'):
            result['header_release'] = data.decode().strip()
        elif path.endswith('/Module.symvers'):
            result['symbol_crc_rows'] = sum(bool(re.match(rb'^0x[0-9a-fA-F]{8}\s+\S+\s+\S+\s+EXPORT_SYMBOL', line))
                                            for line in data.splitlines())
    return role, result


def audit(release, debs, ota_log):
    packages = {f'linux-image-{release}': 'image', f'linux-headers-{release}': 'headers',
                f'linux-modules-trim-{release}': 'modules'}
    entries = {}
    report = {'schema': 1, 'target_release': release, 'packages': entries}
    if ota_log:
        data = ota_log.read_bytes()
        report['ota_transaction'] = {'log_sha256': sha(data), 'reported_success': [
            name for name in packages if f"'{name}' update successfully.".encode() in data]}
    for deb in debs:
        role, entry = inspect_deb(deb.resolve(), release, packages)
        if role in entries:
            raise ValueError(f'duplicate {role} package')
        entries[role] = entry
    missing = [f'need {name}.deb' for name, role in packages.items() if role not in entries]
    if 'image' in entries:
        config = entries['image'].get('config', {})
        for key in ('ARM64', 'MODULES'):
            if config.get(key) != 'y':
                missing.append(f'need CONFIG_{key}=y')
        for key in ('MODVERSIONS', 'MODULE_SIG'):
            if config.get(key) not in ('y', 'n'):
                missing.append(f'unknown CONFIG_{key}')
        if config.get('MODULE_SIG') == 'y' and config.get('MODULE_SIG_FORCE') not in ('y', 'n'):
            missing.append('unknown CONFIG_MODULE_SIG_FORCE')
    if 'modules' in entries and not entries['modules']['module_file_count']:
        missing.append('need modules under the target kernel release')
    if 'headers' in entries:
        headers = entries['headers']
        if headers.get('header_release') != release:
            missing.append('missing or mismatched headers kernel.release')
        if not any(p.endswith('/Makefile') and v['size'] for p, v in headers['members'].items()):
            missing.append('missing headers Makefile')
        if not headers.get('symbol_crc_rows') and entries.get('image', {}).get('config', {}).get('MODVERSIONS') != 'n':
            missing.append('need matching Module.symvers with symbol CRCs')
    report['missing'] = missing
    report['status'] = 'incomplete' if missing else 'inventory-collected'
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release', required=True, help='exact OTA kernel release')
    parser.add_argument('--ota-log', type=Path, help='optional trim-update transaction log')
    parser.add_argument('deb', type=Path, nargs='*', help='archived image, headers and modules DEBs')
    args = parser.parse_args()
    try:
        report = audit(args.release, args.deb, args.ota_log)
    except (OSError, ValueError, subprocess.CalledProcessError, tarfile.TarError) as exc:
        parser.exit(1, f'audit failed: {exc}\n')
    print(json.dumps(report, indent=2, sort_keys=True))
    for issue in report['missing']:
        print(issue, file=sys.stderr)
    return 2 if report['missing'] else 0


if __name__ == '__main__':
    sys.exit(main())
