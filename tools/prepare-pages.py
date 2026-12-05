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
    check(bool(re.fullmatch(r"[0-9a-f]{64}", pin["sha256"])), "Invalid SHA-256")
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
        with tempfile.TemporaryDirectory() as scratch:
            if args.local_archives:
                archive = args.local_archives / pin["asset"]
            else:
                draft = subprocess.check_output(
                    ["gh", "release", "view", pin["tag"], "--json", "isDraft", "--jq", ".isDraft"],
                    text=True, cwd=ROOT,
                ).strip()
                check(draft == "false", f"Fixed Release must be published: {pin['tag']}")
                subprocess.run(["gh", "release", "download", pin["tag"], "--pattern", pin["asset"], "--dir", scratch],
                               check=True, cwd=ROOT)
                archive = Path(scratch) / pin["asset"]
            size += unpack(archive, args.output / pin["directory"], pin)
            check(size < MAX_SITE_BYTES, "Aggregate site exceeds the Pages budget")


if __name__ == "__main__":
    main()
