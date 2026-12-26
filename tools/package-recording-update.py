"""Build a reproducible, additive recording update from a verified base site."""
import argparse
import gzip
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZipFile, ZipInfo

BASE = "2026.12.05-1"
BASE_DIGEST = "fcd2507f6507bd50daf6ca5bc2aca069b2a96cbef73ba9d3a599ada4e060cc2b"
TAG = "2026.12.26-1"
ASSET = f"soundforge-effects-{TAG}.zip"
RECORDINGS = "b0ba21e709acab084c4b714206b77b3640396cb04cf1fcc9f519be758bd0f017"
PART_SIZE = 60 * 1024**2
ROOT = Path(__file__).resolve().parents[1]


def ensure(ok, message):
    if not ok:
        raise ValueError(message)


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def encoded(data):
    return (json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


def package(base, candidate, changes, output):
    subset = (candidate / "recordings.json").read_bytes()
    ensure(sha(subset) == RECORDINGS, "Wrong approved recording candidate")
    new = json.loads(subset)
    full = json.loads((base / "index.json").read_bytes())
    sources = json.loads((base / "recording-sources.json").read_bytes())
    old = {e["file"]: e for e in full["entries"] + full["audio"]}
    entries = {e["id"]: e for e in new["entries"]}
    edits = {e["id"]: e for e in json.loads(changes.read_bytes())}
    changed = {e["id"] for e in sources if entries[e["id"]]["contentId"] != e["contentId"]}
    ensure(len(changed) == 53 and changed == edits.keys(), "Review summary does not match the candidate")
    for row in sources:
        if row["id"] not in changed:
            continue
        entry = entries[row["id"]]
        graph = json.loads(gzip.decompress((candidate / entry["file"]).read_bytes()))
        refs = [n["value"]["audioId"] for n in graph["objects"].values()
                if n["value"].get("schema") == "momo.audio-reference/v1"]
        ensure(len(refs) == 1 and refs[0] != row["audioId"], "Expected one edited audio reference per change")
        previous = {k: row[k] for k in ("contentId", "audioId", "recordingVersion", "name", "names")}
        row.update({k: entry[k] for k in ("contentId", "name", "names")})
        row.update(audioId=refs[0], previous={"tag": BASE, **previous},
                   recordingVersion="edited", edit=edits[row["id"]]["change"])
    full["entries"] = [entries[e["id"]] if e["kind"] == "recording" else e for e in full["entries"]]
    full["audio"] = new["audio"]
    files = {"index.json": encoded(full), "recordings.json": subset, "recording-sources.json": encoded(sources)}
    for e in new["entries"] + new["audio"]:
        name = e["file"]
        if name in old:
            ensure(old[name]["sha256"] == e["sha256"], "An immutable asset changed: " + name)
            continue
        ensure(re.fullmatch(r"(?:graphs/[A-Za-z0-9_-]+\.json|audio/audio-[0-9a-f]{64}\.pcm)\.bin", name), name)
        data = (candidate / name).read_bytes()
        ensure(len(data) == e["bytes"] and sha(data) == e["sha256"], name)
        files[name] = data
    ensure(len(files) == 109, "Unexpected recording update size")
    output.mkdir(parents=True, exist_ok=True)
    archive = output / ASSET
    with ZipFile(archive, "x") as z:
        # Stable date, permissions and order. The graph and PCM payloads are already gzip-compressed.
        for name, data in sorted(files.items()):
            info = ZipInfo(name, (2026, 12, 26, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data)
    blob = archive.read_bytes()
    pin = {"tag": TAG, "asset": ASSET, "sha256": sha(blob), "bytes": len(blob), "directory": BASE,
           "base": {"tag": BASE, "sha256": BASE_DIGEST}}
    parts = []
    size = (len(blob) + PART_SIZE - 1) // PART_SIZE
    step = (len(blob) + size - 1) // size
    for off in range(0, len(blob), step):
        part = blob[off:off + step]
        name = f"{ASSET}.part{len(parts)+1:02d}"
        with (output / name).open("xb") as handle:
            handle.write(part)
        parts.append({"asset": name, "bytes": len(part), "sha256": sha(part)})
    transport = json.loads((ROOT / "transport-parts.json").read_bytes())
    ensure(transport["archives"].setdefault(TAG, parts) == parts, "Part hashes differ from existing pin")
    for name, data in [("release.json", pin), ("transport-parts.json", transport)]:
        (output / name).write_bytes((json.dumps(data, indent=2) + "\n").encode())
    print(json.dumps({"pin": pin, "parts": parts, "files": len(files)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("base", "candidate", "dispositions", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    package(args.base, args.candidate, args.dispositions, args.output)
