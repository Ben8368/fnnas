"""Package built Umi kernels and select the latest promoted 6.18.y release."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen


REPOSITORY = r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+"
DEFAULT_BRANCH = "main"
WORKFLOW = ".github/workflows/build-kernel.yml"
SHA = r"[0-9a-f]{40}"
HASH = r"[0-9a-f]{64}"
PROFILE_RATE = {"release": "60", "csot-60": "60", "csot-90": "90"}
LOCAL_MODEM_PROFILE = "csot-90-touch-audio-lte"
LOCAL_TOUCH_PROFILES = {"csot-90-touch", "csot-90-touch-audio", LOCAL_MODEM_PROFILE}
LOCAL_AUDIO_PROFILES = {"csot-90-audio", "csot-90-touch-audio", LOCAL_MODEM_PROFILE}
LOCAL_PROFILE_RATE = {**PROFILE_RATE, **dict.fromkeys(LOCAL_TOUCH_PROFILES | LOCAL_AUDIO_PROFILES, "90")}
VERSION = r"6\.18\.(?:0|[1-9][0-9]*)"
ASSET = re.compile(rf"(?P<version>{VERSION})-qualcomm-sm8250-xiaomi-umi-csot(?P<rate>60|90)\.tar\.gz")
BOOT_FILES = ("arch/arm64/boot/Image", "boot-csot.dtb", "native-display-cmdline")
FILES = (*BOOT_FILES, "include/config/kernel.release", ".config", "System.map",
         "SHA256SUMS", "refresh", "kernel-source.tsv", "armbian-patches.tsv", "display-source.sha", "build.json")


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_kernel(root):
    for name in FILES[:-1]:
        if not (root / name).is_file():
            raise ValueError(f"Missing kernel file: {name}")
    version, commit = (root / "kernel-source.tsv").read_text().split()
    rate = (root / "refresh").read_text().strip()
    release = f"{version}-csot{rate}-sm8250"
    if (not re.fullmatch(VERSION, version) or not re.fullmatch(r"[0-9a-f]{40}", commit)
            or rate not in ("60", "90")
            or (root / "include/config/kernel.release").read_text().strip() != release):
        raise ValueError("Umi kernel source, refresh rate and kernel.release do not agree")
    expected = {name: sha256(root / name) for name in BOOT_FILES}
    actual = {}
    for line in (root / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        if name in actual:
            raise ValueError(f"Duplicate boot checksum for {name}")
        actual[name] = digest
    if actual != expected:
        raise ValueError("Umi boot files failed SHA256SUMS verification")
    return version, rate, release


def pack(kernel, module_root, output, profile, source):
    version, rate, release = read_kernel(kernel)
    module_path = f"lib/modules/{release}"
    if not (module_root / module_path / "modules.dep").is_file():
        raise ValueError(f"Missing installed module index for {release}")
    name = f"{version}-qualcomm-sm8250-xiaomi-umi-csot{rate}.tar.gz"
    with tempfile.TemporaryDirectory(dir=output) as work:
        bundle = Path(work) / name
        identity = Path(work) / "build.json"
        identity.write_text(json.dumps({
            "version": version, "profile": profile, "source_commit": source,
            "linux_commit": (kernel / "kernel-source.tsv").read_text().split()[1],
            "patches_sha256": sha256(kernel / "armbian-patches.tsv"),
        }, sort_keys=True) + "\n")
        profile_marker = kernel / "touch-profile"
        touch = profile_marker.read_text().strip() if profile_marker.is_file() else "off"
        expected_touch = "st-fts" if profile in LOCAL_TOUCH_PROFILES else "off"
        audio_marker = kernel / "audio-profile"
        audio = audio_marker.read_text().strip() if audio_marker.is_file() else "0"
        expected_audio = "1" if profile in LOCAL_AUDIO_PROFILES else "0"
        modem_marker = kernel / "modem-profile"
        modem = modem_marker.read_text().strip() if modem_marker.is_file() else "0"
        expected_modem = "1" if profile == LOCAL_MODEM_PROFILE else "0"
        if (LOCAL_PROFILE_RATE.get(profile) != rate or touch != expected_touch
                or audio != expected_audio or modem != expected_modem or not re.fullmatch(SHA, source)):
            raise ValueError("Build profile or source SHA does not match the package")
        with tarfile.open(bundle, "w:gz", compresslevel=3) as archive:
            for name_in_bundle in FILES[:-1]:
                archive.add(kernel / name_in_bundle, arcname=name_in_bundle)
            archive.add(identity, arcname="build.json")
            archive.add(module_root / module_path, arcname=module_path)
        # Never overwrite an existing package for this version and profile.
        os.link(bundle, output / name)
    print(output / name)


def release_api(repo, path):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "sm8250-umi-kernel"}
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(f"https://api.github.com/repos/{repo}/{path}", headers=headers)
    with urlopen(request, timeout=60) as response:
        return json.load(response)


def tag_for(version, rate, source):
    return f"umi-kernel-{version}-csot{rate}-{source}"


def acceptance_record(record, context):
    required = {"source_commit", "linux_commit", "profile", "package_sha256"}
    if context.get("build_origin") == "local":
        required.add("build_origin")
        if {"run_id", "run_attempt"} & record.keys():
            raise ValueError("A local build must not claim a CI run")
    else:
        required.update(("run_id", "run_attempt"))
    if any(record.get(key) != context[key] for key in required):
        raise ValueError("Acceptance does not identify the exact build and package")
    if (record["result"] != "pass" or record["device"] != "xiaomi-umi"
            or record["method"] not in {"fastboot-boot", "native-fastboot-flash"} or record["scope"] != "kernel"
            or not record["operator"].strip() or not record["tested_at"].strip()
            or not re.fullmatch(HASH, record["evidence_sha256"])):
        raise ValueError("Missing passed physical Umi kernel acceptance")
    if record["method"] == "native-fastboot-flash":
        if (type(record["dtbo_index"]) is not int or record["dtbo_index"] < 0
                or any(not re.fullmatch(HASH, record[key]) for key in
                       ("dtbo_sha256", "boot_sha256", "rootfs_sha256"))):
            raise ValueError("Native acceptance must identify the installed image pair and stock DTBO")


def verify_evidence(record, context, text):
    release = f"{context['version']}-csot{PROFILE_RATE[context['profile']]}-sm8250"
    package = context["package_sha256"]
    if record["method"] == "native-fastboot-flash":
        expected = {f"UMI_NATIVE: {key}={record[key]}" for key in
                    ("dtbo_index", "dtbo_sha256", "boot_sha256", "rootfs_sha256")}
        expected.update((f"UMI_NATIVE: kernel={release}", f"UMI_NATIVE: artifact_sha256={package}",
                         "UMI_NATIVE: recovery=fastboot-to-fnos"))
    else:
        expected = {f"UMI_PROBE: PID1 kernel={release}", f"UMI_PROBE: artifact_sha256={package}",
                    "UMI_PROBE_REPORT_END", "Android sys.boot_completed=1"}
    if not expected <= set(text.splitlines()):
        raise ValueError(f"Evidence is incomplete for {record['method']}")


def describe_release(repo, release, rate, requested, source_repo=None, source_branch=DEFAULT_BRANCH):
    prefix = "umi-kernel-"
    if release["draft"] or release["prerelease"] or not release["tag_name"].startswith(prefix):
        return None
    data = json.loads(release["body"])
    version, source = data["version"], data["source_commit"]
    ci = (data.get("schema") == 1 and "build_origin" not in data
          and all(type(data.get(key)) is int and data[key] >= 1 for key in ("run_id", "run_attempt")))
    local = (data.get("schema") == 2 and data.get("build_origin") == "local"
             and not ({"run_id", "run_attempt"} & data.keys()))
    if (not (ci or local) or data["repository"].casefold() != repo.casefold()
            or data["build_repository"].casefold() != (source_repo or repo).casefold() or data["branch"] != source_branch
            or not re.fullmatch(VERSION, version) or (requested != "auto" and version != requested)
            or not re.fullmatch(SHA, source) or not re.fullmatch(SHA, data["linux_commit"])
            or not re.fullmatch(HASH, data["patches_sha256"]) or PROFILE_RATE.get(data["profile"]) != rate
            or release["tag_name"] != tag_for(version, rate, source)):
        return None
    acceptance_record(data["acceptance"], data)
    assets = {asset["name"]: asset for asset in release["assets"] if asset["state"] == "uploaded"}
    package = assets[f"{version}-qualcomm-sm8250-xiaomi-umi-csot{rate}.tar.gz"]
    if (not re.fullmatch(HASH, data["package_sha256"])
            or package["digest"] != f"sha256:{data['package_sha256']}"
            or assets["device-evidence.log"]["digest"] != f"sha256:{data['acceptance']['evidence_sha256']}"):
        return None
    tag = release_api(repo, f"git/ref/tags/{release['tag_name']}")["object"]
    if tag["type"] != "commit" or tag["sha"] != source:
        return None
    return version, package, release["tag_name"], data


def select_asset(repo, rate, version, source_repo=None, source_branch=DEFAULT_BRANCH):
    candidates = []
    page = 1
    while True:
        releases = release_api(repo, f"releases?per_page=100&page={page}")
        for release in releases:
            try:
                candidate = describe_release(repo, release, rate, version, source_repo, source_branch)
            except (KeyError, TypeError, ValueError):
                continue
            except HTTPError as error:
                if error.code != 404:
                    raise
                continue
            if candidate:
                candidates.append(candidate)
        if len(releases) < 100:
            break
        page += 1
    if not candidates:
        raise ValueError(f"{repo} has no accepted Umi CSOT {rate} Hz kernel for {version}")
    # REST returns newest releases first. For the same version prefer the first eligible promotion.
    return max(candidates, key=lambda item: int(item[0].rsplit(".", 1)[1]))


def fetch(repo, version, rate, asset, tag, provenance, output):
    if output.exists() or output.is_symlink():
        raise ValueError(f"Output already exists: {output}")
    digest = asset.get("digest") or ""
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError(f"GitHub did not provide a SHA-256 digest for {asset['name']}")
    url = f"https://github.com/{repo}/releases/download/{tag}/{asset['name']}"
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        bundle = Path(work) / asset["name"]
        with urlopen(url, timeout=120) as response, bundle.open("wb") as stream:
            shutil.copyfileobj(response, stream)
        if bundle.stat().st_size != asset["size"] or f"sha256:{sha256(bundle)}" != digest:
            raise ValueError(f"Release asset digest or size mismatch: {asset['name']}")
        unpacked = Path(work) / "kernel"
        unpack_kernel(bundle, version, rate, provenance, unpacked)
        (unpacked / "promotion.json").write_text(json.dumps({**provenance, "tag": tag}, indent=2) + "\n")
        unpacked.rename(output)


def unpack_kernel(bundle, version, rate, provenance, output):
    module_path = f"lib/modules/{version}-csot{rate}-sm8250"
    with tarfile.open(bundle, "r:gz") as archive:
        members = archive.getmembers()
        seen = set()
        for member in members:
            name = member.name
            allowed = (name in FILES and member.isfile()) or (
                (name == module_path or name.startswith(module_path + "/"))
                and (member.isdir() or member.isfile())
            )
            if not allowed or name in seen or ".." in Path(name).parts:
                raise ValueError(f"Unexpected kernel archive member: {name}")
            seen.add(name)
        archive.extractall(output, members=members, filter="data")
    build = read_build(output)
    if (not (output / module_path / "modules.dep").is_file()
            or any(build[key] != provenance[key] for key in build)):
        raise ValueError(f"Archive contents or provenance do not match {bundle.name}")


def read_build(root):
    version, rate, _ = read_kernel(root)
    build = json.loads((root / "build.json").read_text())
    if (set(build) != {"source_commit", "linux_commit", "profile", "version", "patches_sha256"}
            or LOCAL_PROFILE_RATE.get(build["profile"]) != rate or build["version"] != version
            or not re.fullmatch(SHA, build["source_commit"])
            or build["linux_commit"] != (root / "kernel-source.tsv").read_text().split()[1]
            or build["patches_sha256"] != sha256(root / "armbian-patches.tsv")):
        raise ValueError("Build identity differs from the kernel bundle")
    return build


def gh(*arguments):
    return subprocess.check_output(["gh", *arguments], encoding="utf-8").strip()


def check_run(args):
    if args.profile not in PROFILE_RATE or not re.fullmatch(SHA, args.source):
        raise ValueError("Require a full source SHA and a release profile")
    if min(args.run_id, args.run_attempt) < 1:
        raise ValueError("Require positive run ID and attempt")
    repo = args.source_repo
    run = json.loads(gh("api", f"repos/{repo}/actions/runs/{args.run_id}/attempts/{args.run_attempt}"))
    if (run["head_repository"]["full_name"].casefold() != repo.casefold() or run["head_branch"] != args.source_branch
            or run["head_sha"] != args.source or run["conclusion"] != "success"
            or run["event"] not in {"push", "workflow_dispatch"} or run["path"].split("@", 1)[0] != WORKFLOW
            or run["id"] != args.run_id or run["run_attempt"] != args.run_attempt):
        raise ValueError("Not a successful build of the explicitly authorized branch, SHA and attempt")
    branch = quote(args.source_branch, safe="")
    tip = json.loads(gh("api", f"repos/{repo}/branches/{branch}"))["commit"]["sha"]
    relation = json.loads(gh("api", f"repos/{repo}/compare/{args.source}...{tip}?per_page=1"))
    if relation["status"] not in {"ahead", "identical"} or relation["merge_base_commit"]["sha"] != args.source:
        raise ValueError("Source commit is no longer on the authorized development branch")


def download_candidate(args, root):
    gh("run", "download", str(args.run_id), "--repo", args.source_repo, "--dir", str(root),
       "--name", f"umi-{args.profile}-{args.run_id}-{args.run_attempt}")
    rate = PROFILE_RATE[args.profile]
    bundles = [path for path in root.iterdir() if ASSET.fullmatch(path.name)]
    if len(bundles) != 1 or not bundles[0].is_file():
        raise ValueError("Expected one kernel bundle")
    bundle, = bundles
    with tarfile.open(bundle, "r:gz") as archive:
        identity = json.load(archive.extractfile("build.json"))
        patches = archive.extractfile("armbian-patches.tsv").read()
        linux = archive.extractfile("kernel-source.tsv").read().decode().split()
    match = ASSET.fullmatch(bundle.name)
    version = match["version"]
    if (len(linux) != 2 or identity != {"source_commit": args.source, "linux_commit": linux[1],
                                       "profile": args.profile, "version": version,
                                       "patches_sha256": hashlib.sha256(patches).hexdigest()}
            or match["rate"] != rate or linux[0] != version or not re.fullmatch(SHA, linux[1])
            or (root / "project.sha").read_text().strip() != args.source
            or (root / "kernel-source.tsv").read_text().split() != linux
            or (root / "armbian-patches.tsv").read_bytes() != patches):
        raise ValueError("Artifact provenance does not match the run")
    return bundle, {**identity, "schema": 1, "build_repository": args.source_repo, "branch": args.source_branch,
                    "run_id": args.run_id, "run_attempt": args.run_attempt, "package_sha256": sha256(bundle)}


def fetch_candidate(args):
    output = args.output
    if output.exists() or output.is_symlink():
        raise ValueError(f"Output already exists: {output}")
    if not re.fullmatch(HASH, args.package_sha256):
        raise ValueError("Require the candidate package SHA-256")
    check_run(args)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        root = Path(work)
        bundle, data = download_candidate(args, root)
        if data["package_sha256"] != args.package_sha256:
            raise ValueError("Candidate package SHA-256 mismatch")
        unpacked = root / "kernel-files"
        unpack_kernel(bundle, data["version"], PROFILE_RATE[args.profile], data, unpacked)
        (unpacked / "candidate.json").write_text(json.dumps({**data, "status": "debug-candidate"}, indent=2) + "\n")
        unpacked.rename(output)


def open_local_package(args, root, unpacked):
    """Copy the selected byte stream once, verify it, and extract only known files."""
    path = args.local_package
    match = ASSET.fullmatch(path.name)
    if (path.is_symlink() or not path.is_file() or not match
            or LOCAL_PROFILE_RATE[args.profile] != match["rate"]
            or not all(re.fullmatch(pattern, value or "") for pattern, value in
                       ((SHA, args.source), (SHA, args.linux_commit), (HASH, args.package_sha256)))):
        raise ValueError("Require a regular local Umi package, pinned source/Linux SHAs, profile and SHA-256")
    bundle = root / path.name
    shutil.copyfile(path, bundle)
    if sha256(bundle) != args.package_sha256:
        raise ValueError("Local package SHA-256 mismatch")
    # Match the identity again after safe extraction and verify the patch manifest
    # and boot checksums, not just the claimed archive filename.
    with tarfile.open(bundle, "r:gz") as archive:
        member = archive.getmember("armbian-patches.tsv")
        if not member.isfile() or member.size > 16 * 1024 * 1024:
            raise ValueError("Invalid patch manifest in local package")
        patches_sha = hashlib.sha256(archive.extractfile(member).read()).hexdigest()
    data = {"source_commit": args.source, "linux_commit": args.linux_commit,
            "profile": args.profile, "version": match["version"], "patches_sha256": patches_sha,
            "package_sha256": args.package_sha256, "schema": 2, "build_origin": "local",
            "build_repository": args.source_repo, "branch": args.source_branch}
    unpack_kernel(bundle, match["version"], match["rate"], data, unpacked)
    return bundle, data


def fetch_local(args):
    output = args.output
    if output.exists() or output.is_symlink():
        raise ValueError(f"Output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        root = Path(work)
        unpacked = root / "kernel-files"
        _, data = open_local_package(args, root, unpacked)
        (unpacked / "local-build.json").write_text(json.dumps({**data, "status": "local-debug"}, indent=2) + "\n")
        unpacked.rename(output)


def promote(args):
    if args.publish and (not args.operator or gh("api", "user", "--jq", ".login").casefold() != args.operator.casefold()):
        raise ValueError("Publication requires --operator matching the authorized local GitHub login")
    repo = args.source_repo
    destination = args.release_repo or repo
    if not re.fullmatch(REPOSITORY, destination):
        raise ValueError("Use OWNER/REPO for the release target")
    if args.local_package:
        if args.run_id is not None or args.run_attempt is not None:
            raise ValueError("Select either a local package or a CI run, not both")
    else:
        if args.run_id is None or args.run_attempt is None or args.linux_commit or args.package_sha256:
            raise ValueError("CI promotion requires --run-id and --run-attempt; local pins require --local-package")
    if args.publish or not args.local_package:
        destination_data = json.loads(gh("api", f"repos/{destination}"))
        if destination_data["private"] or (args.publish and not destination_data.get("permissions", {}).get("admin")):
            raise ValueError("The release catalog must be public; publishing requires repository admin access")
        destination = destination_data["full_name"]
    if not args.local_package:
        check_run(args)
    elif args.publish:
        # Ensure the tested source is published on the maintained branch,
        # without moving any branch or relying on a workflow run.
        if not re.fullmatch(SHA, args.source):
            raise ValueError("Require the full local build source SHA")
        branch = quote(args.source_branch, safe="")
        commit = json.loads(gh("api", f"repos/{repo}/compare/{args.source}...{branch}"))
        if commit["status"] not in {"ahead", "identical"} or commit["merge_base_commit"]["sha"] != args.source:
            raise ValueError("The local build source is not an ancestor of the maintained branch")
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        if args.local_package:
            bundle, data = open_local_package(args, root, root / "kernel-files")
        else:
            bundle, data = download_candidate(args, root)
        data["repository"] = destination
        rate = PROFILE_RATE[args.profile]
        version = data["version"]
        record = json.loads(args.acceptance.read_text(encoding="utf-8"))
        acceptance_record(record, data)
        evidence = root / "device-evidence.log"
        if not args.evidence.is_file() or not args.evidence.stat().st_size:
            raise ValueError("Provide the actual physical-device evidence log")
        shutil.copyfile(args.evidence, evidence)
        if sha256(evidence) != record["evidence_sha256"]:
            raise ValueError("Physical device evidence digest mismatch")
        verify_evidence(record, data, evidence.read_text(encoding="utf-8", errors="replace"))
        data["acceptance"] = record
        tag = tag_for(version, rate, args.source)
        print(json.dumps({**data, "tag": tag}, indent=2))
        if not args.publish:
            return
        notes = root / "notes.json"
        notes.write_text(json.dumps(data, indent=2) + "\n")
        # Explicitly create a lightweight ref to the tested SHA. Existing refs are never reused.
        if destination.casefold() == repo.casefold():
            gh("api", "--method", "POST", f"repos/{repo}/git/refs", "-f", f"ref=refs/tags/{tag}",
               "-f", f"sha={args.source}")
        else:
            # Copy the commit object with the tag. Never create/update a destination branch.
            checkout = root / "source"
            subprocess.run(["git", "init", "-q", checkout], check=True)
            subprocess.run(["git", "-C", checkout, "fetch", "--no-tags", "--depth=1",
                            f"https://github.com/{repo}.git", args.source], check=True)
            subprocess.run(["git", "-C", checkout, "push", f"https://github.com/{destination}.git",
                            f"{args.source}:refs/tags/{tag}"], check=True)
        gh("release", "create", tag, str(bundle), str(evidence), "--repo", destination, "--verify-tag",
           "--title", tag, "--notes-file", str(notes), "--draft", "--latest=false")
        draft = json.loads(gh("release", "view", tag, "--repo", destination, "--json", "databaseId"))
        release_id = draft["databaseId"]
        uploaded = json.loads(gh("api", f"repos/{destination}/releases/{release_id}/assets"))
        digests = {asset["name"]: asset.get("digest") for asset in uploaded if asset["state"] == "uploaded"}
        if digests != {path.name: f"sha256:{sha256(path)}" for path in (bundle, evidence)}:
            raise ValueError(f"Asset digest mismatch; {tag} remains a draft")
        ref = json.loads(gh("api", f"repos/{destination}/git/ref/tags/{tag}"))["object"]
        if ref["type"] != "commit" or ref["sha"] != args.source:
            raise ValueError(f"Tag moved; {tag} remains a draft")
        print(gh("release", "edit", tag, "--repo", destination, "--draft=false", "--latest=false"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("query", "fetch", "audit-tag"):
        request = commands.add_parser(command)
        request.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"),
                             required=not os.environ.get("GITHUB_REPOSITORY"), help="release catalog OWNER/REPO")
        request.add_argument("--refresh", choices=("60", "90"), default="90")
        request.add_argument("--version", default="auto")
        if command == "fetch":
            request.add_argument("output", type=Path)
        if command == "audit-tag":
            request.add_argument("tag")
    package = commands.add_parser("pack")
    package.add_argument("kernel", type=Path)
    package.add_argument("module_root", type=Path)
    package.add_argument("output", type=Path)
    package.add_argument("--profile", required=True, choices=LOCAL_PROFILE_RATE)
    package.add_argument("--source", required=True)
    promotion = commands.add_parser("promote", help="verify a physical acceptance and optionally publish")
    candidate = commands.add_parser("fetch-candidate", help="verify and unpack one CI build for local debugging")
    candidate.add_argument("output", type=Path)
    candidate.add_argument("--package-sha256", required=True)
    local = commands.add_parser("fetch-local", help="verify and unpack one locally compiled debug package")
    local.add_argument("output", type=Path)
    for request in (promotion, local):
        local_only = request is local
        request.add_argument("--local-package", type=Path, required=local_only)
        request.add_argument("--linux-commit", required=local_only)
        request.add_argument("--package-sha256", required=local_only)
    for request in (promotion, candidate, local):
        request.add_argument("--source", required=True)
        choices = LOCAL_PROFILE_RATE if request is local else PROFILE_RATE
        request.add_argument("--profile", required=True, choices=choices)
    for request in (promotion, candidate):
        request.add_argument("--run-id", required=request is candidate, type=int)
        request.add_argument("--run-attempt", required=request is candidate, type=int)
    for request in [commands.choices[name] for name in ("query", "fetch", "audit-tag", "fetch-candidate", "fetch-local", "promote")]:
        request.add_argument("--source-repo",
                             default=os.environ.get("GITHUB_REPOSITORY")
                             if request in (promotion, candidate, local) else None,
                             help="build source OWNER/REPO (defaults to catalog for query/fetch)")
        request.add_argument("--source-branch", default=DEFAULT_BRANCH)
    promotion.add_argument("--operator", help="authorized GitHub login; required with --publish")
    promotion.add_argument("--acceptance", required=True, type=Path)
    promotion.add_argument("--evidence", required=True, type=Path)
    promotion.add_argument("--release-repo", help="separate public catalog owned by the maintainer")
    promotion.add_argument("--publish", action="store_true", help="create tag and release (default: verify only)")
    args = parser.parse_args()
    try:
        if args.command != "pack":
            if args.source_repo and not re.fullmatch(REPOSITORY, args.source_repo):
                raise ValueError("Use OWNER/REPO for the build source repository")
            if args.command in {"promote", "fetch-candidate"} and not args.source_repo:
                raise ValueError("Pass --source-repo OWNER/REPO")
            if (not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./-]*", args.source_branch)
                    or args.source_branch.startswith("/")
                    or subprocess.run(["git", "check-ref-format", f"refs/heads/{args.source_branch}"],
                                      check=False).returncode):
                raise ValueError("Invalid build source branch")
        if args.command == "fetch-candidate":
            fetch_candidate(args)
            return
        if args.command == "fetch-local":
            fetch_local(args)
            return
        if args.command == "promote":
            promote(args)
            return
        if args.command == "pack":
            pack(args.kernel, args.module_root, args.output, args.profile, args.source)
            return
        if not re.fullmatch(REPOSITORY, args.repo):
            raise ValueError("Use OWNER/REPO for the GitHub release repository")
        if args.version != "auto" and not re.fullmatch(VERSION, args.version):
            raise ValueError("Select auto or a concrete 6.18.x release")
        if args.command == "audit-tag":
            tag_match = re.fullmatch(r"umi-kernel-(6\.18\.[0-9]+)-csot(60|90)-([0-9a-f]{40})", args.tag)
            if not tag_match:
                raise ValueError("Require an exact promoted Umi kernel tag")
            release = release_api(args.repo, f"releases/tags/{args.tag}")
            if (release["tag_name"] != args.tag or not describe_release(
                    args.repo, release, tag_match[2], tag_match[1], args.source_repo, args.source_branch)):
                raise ValueError("Tag, release and evidence digest metadata do not agree")
            print(args.tag)
            return
        version, asset, tag, provenance = select_asset(args.repo, args.refresh, args.version, args.source_repo, args.source_branch)
        if args.command == "fetch":
            fetch(args.repo, version, args.refresh, asset, tag, provenance, args.output)
        print(f"{version}\t{asset['name']}")
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError, tarfile.TarError) as error:
        parser.exit(1, f"Umi kernel release: {error}\n")


if __name__ == "__main__":
    main()
