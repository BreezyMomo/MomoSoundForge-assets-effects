"""Build Pages from hash-pinned effect archives and validate every resource."""
import argparse
import hashlib
import json
import re
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
MAX_SITE_BYTES = 1024 ** 3
SHA256 = re.compile(r"[0-9a-f]{64}")
VERSION = re.compile(r"\d{4}\.\d{2}\.\d{2}-[1-9]\d*")
PAYLOAD = re.compile(r"(?:graphs/[A-Za-z0-9_-]+\.json|audio/audio-[0-9a-f]{64}\.pcm)\.bin")
JSON_FILES = {"index.json", "recordings.json", "recording-sources.json"}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def checked_pin(data):
    pin = json.loads(data)
    check(bool(VERSION.fullmatch(pin["tag"])), "Expected a fixed release tag")
    check(pin["directory"] == pin["tag"], "Release directory differs from its tag")
    check(pin["asset"] == f"soundforge-effects-{pin['tag']}.zip", "Unexpected attachment name")
    check(bool(SHA256.fullmatch(pin["sha256"])), "Invalid SHA-256")
    check(type(pin["bytes"]) is int and 0 < pin["bytes"] < MAX_SITE_BYTES, "Invalid archive size")
    return pin


def release_pins():
    current = checked_pin((ROOT / "release.json").read_bytes())
    commits = subprocess.check_output(
        ["git", "rev-list", "--first-parent", "HEAD", "--", "release.json"],
        cwd=ROOT, text=True,
    ).splitlines()
    versions = {current["tag"]: current}
    for commit in commits:
        data = subprocess.check_output(["git", "show", f"{commit}:release.json"], cwd=ROOT)
        pin = checked_pin(data)
        check(versions.setdefault(pin["tag"], pin) == pin, f"An immutable pin changed: {pin['tag']}")
    return versions.values()


def transport_parts(pin):
    path = ROOT / "transport-parts.json"
    if not path.exists():
        return []
    document = json.loads(path.read_bytes())
    check(document["schema"] == "momo.effects-release-parts/v1", "Invalid archive transport manifest")
    parts = document["archives"].get(pin["tag"])
    if parts is None:
        return []
    check(2 <= len(parts) <= 32, f"Invalid number of archive parts: {pin['tag']}")
    for index, part in enumerate(parts, 1):
        check(part["asset"] == f"{pin['asset']}.part{index:02d}"
              and type(part["bytes"]) is int and 0 < part["bytes"] < pin["bytes"]
              and bool(SHA256.fullmatch(part["sha256"])), f"Invalid archive part {index}: {pin['tag']}")
    check(sum(part["bytes"] for part in parts) == pin["bytes"], f"Incorrect transport total: {pin['tag']}")
    return parts


def matches_file(path, pin):
    if not path.is_file() or path.stat().st_size != pin["bytes"]:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == pin["sha256"]


def assemble_archive(parts_dir, out, pin, parts):
    check(bool(parts), f"No usable release archive or split transport: {pin['asset']}")
    total = hashlib.sha256()
    with out.open("xb") as destination:
        for part in parts:
            path = parts_dir / part["asset"]
            check(path.is_file() and path.stat().st_size == part["bytes"], f"Missing or incomplete transport part: {part['asset']}")
            digest = hashlib.sha256()
            with path.open("rb") as source:
                while block := source.read(1024 ** 2):
                    total.update(block)
                    digest.update(block)
                    destination.write(block)
            check(digest.hexdigest() == part["sha256"], f"Transport part has changed: {part['asset']}")
    check(out.stat().st_size == pin["bytes"] and total.hexdigest() == pin["sha256"],
          f"Reassembled archive does not match release pin: {pin['asset']}")
    print(f"Reassembled {pin['asset']} from {len(parts)} independently verified parts", flush=True)
    return out


def download_release(pin, names, directory):
    command = ["gh", "release", "download", pin["tag"], "--dir", str(directory)]
    for name in names:
        command.extend(["--pattern", name])
    subprocess.run(command, check=True, cwd=ROOT)


def resolve_archive(pin, scratch, local):
    if local is not None:
        archive = local / pin["asset"]
        if matches_file(archive, pin):
            return archive
        return assemble_archive(local, scratch / pin["asset"], pin, transport_parts(pin))

    raw = subprocess.check_output(
        ["gh", "release", "view", pin["tag"], "--json", "isDraft,assets"],
        cwd=ROOT,
    )
    release = json.loads(raw)
    check(release["isDraft"] is False, f"Fixed Release must be published: {pin['tag']}")
    assets = {asset["name"]: asset["size"] for asset in release["assets"]
              if asset.get("state", "uploaded") == "uploaded"}
    archive = scratch / pin["asset"]
    if assets.get(pin["asset"]) == pin["bytes"]:
        try:
            download_release(pin, [pin["asset"]], scratch)
        except subprocess.CalledProcessError:
            if not transport_parts(pin):
                raise
        else:
            if matches_file(archive, pin):
                return archive
    parts = transport_parts(pin)
    check(bool(parts), f"No usable release archive or split transport: {pin['asset']}")
    for part in parts:
        check(assets.get(part["asset"]) == part["bytes"], f"Missing or incomplete release part: {part['asset']}")
    parts_dir = scratch / "parts"
    parts_dir.mkdir()
    download_release(pin, [part["asset"] for part in parts], parts_dir)
    return assemble_archive(parts_dir, parts_dir / pin["asset"], pin, parts)


def validate_catalogs(site):
    full = json.loads((site / "index.json").read_bytes())
    subset = json.loads((site / "recordings.json").read_bytes())
    sources = json.loads((site / "recording-sources.json").read_bytes())
    schema = "momo.remote-sound-library/v1"
    check(full["schema"] == schema and full["libraryId"] == "momo-soundforge-effects", "Wrong full catalog identity")
    check(subset["schema"] == schema and subset["libraryId"] == "momo-soundforge-effects-recordings", "Wrong recordings catalog identity")
    check(subset["name"] == "SoundForge 实录音效", "Wrong recordings catalog name")
    check(all(e["kind"] in {"recording", "sound", "synth"} for e in full["entries"]), "Unexpected resource in effect catalog")
    entries = [e for e in full["entries"] if e["kind"] == "recording"]
    check(entries == subset["entries"] and subset["audio"] == full["audio"], "Recording catalog is not the approved subset")
    expected_paths = JSON_FILES | {e["file"] for e in full["entries"] + full["audio"]}
    check({f.relative_to(site).as_posix() for f in site.rglob("*") if f.is_file()} == expected_paths, "Unexpected archive file set")
    by_id = {row["id"]: row for row in sources}
    audio_by_id = {row["audioId"]: row for row in full["audio"]}
    check(len(by_id) == len(sources) == len(entries), "Incorrect provenance coverage")
    for entry in entries:
        row = by_id.get(entry["id"])
        check(row and (row["name"], row["contentId"]) == (entry["name"], entry["contentId"]),
              f"Provenance identity differs for {entry['id']}")
        check(row["audioId"] in audio_by_id and row["source"].get("license") == "CC0 1.0"
              and bool(row["source"].get("url")), f"Missing CC0 provenance for {entry['id']}")
    subprocess.run(["node", str(ROOT / "tools" / "verify-pages-library.mjs"), str(site)], check=True)
    # Make the subset pass the same standalone graph/dependency verifier.
    with tempfile.TemporaryDirectory(dir=site.parent) as scratch:
        recording_site = Path(scratch)
        (recording_site / "index.json").write_bytes((site / "recordings.json").read_bytes())
        for path in {row["file"] for row in subset["entries"] + subset["audio"]}:
            destination = recording_site / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.hardlink_to(site / path)
        subprocess.run(["node", str(ROOT / "tools" / "verify-pages-library.mjs"), str(recording_site)], check=True)


def unpack(archive, site, pin):
    with archive.open("rb") as stream:
        check(archive.stat().st_size == pin["bytes"] and hashlib.file_digest(stream, "sha256").hexdigest() == pin["sha256"],
              f"Release archive has changed: {pin['asset']}")
    with ZipFile(archive) as package:
        entries = package.infolist()
        size = sum(item.file_size for item in entries)
        check(0 < len(entries) < 11000 and 0 < size < MAX_SITE_BYTES, "Release exceeds the site budget")
        names = {item.filename for item in entries}
        check(len(names) == len(entries) and JSON_FILES <= names, "Duplicate or missing archive metadata")
        site.mkdir(parents=True, exist_ok=False)
        for item in entries:
            name = item.filename
            check(name in JSON_FILES or bool(PAYLOAD.fullmatch(name)), f"Unexpected archive path: {name}")
            check(stat.S_IFMT(item.external_attr >> 16) in (0, stat.S_IFREG), f"Not a regular file: {name}")
            if name in JSON_FILES:
                check(0 < item.file_size <= 8 * 1024 ** 2, f"Metadata file out of range: {name}")
            target = site / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with package.open(item) as source, target.open("xb") as destination:
                shutil.copyfileobj(source, destination)
    validate_catalogs(site)
    print(f"Verified {pin['directory']}: {pin['sha256']}", flush=True)
    return size


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--local-archives", type=Path)
    parser.add_argument("--current-only", action="store_true", help="Verify the current pin locally before repository initialization")
    args = parser.parse_args()
    if args.current_only and args.local_archives is None:
        parser.error("--current-only requires --local-archives")
    args.output.mkdir(parents=True, exist_ok=True)
    check(not any(args.output.iterdir()), "The output directory must be empty")
    pins = [checked_pin((ROOT / "release.json").read_bytes())] if args.current_only else release_pins()
    size = 0
    for pin in pins:
        with tempfile.TemporaryDirectory(dir=args.output.parent) as scratch:
            archive = resolve_archive(pin, Path(scratch), args.local_archives)
            size += unpack(archive, args.output / pin["directory"], pin)
            check(size < MAX_SITE_BYTES, "Aggregate site exceeds the Pages budget")


if __name__ == "__main__":
    main()
