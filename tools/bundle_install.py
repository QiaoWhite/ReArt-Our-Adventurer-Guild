"""Handle length-changing UnityFS segments with bounded memory.

This module is shared by the installer (frozen into the EXE: keep it
dependency free), the build pipeline (stage_apply.py) and the distribution
tests, so it also owns the ordered-stage-chain description in stages.json.
"""
import hashlib
import json
import zlib
from pathlib import Path

# Historical chain, still used when a payload directory predates stages.json.
LEGACY_STAGES = ("bundle.json", "bundle-combat.json", "bundle-wolf.json", "bundle-wolf-rig.json")


def copy_range(source, destination, count):
    while count:
        chunk = source.read(min(count, 1024 * 1024))
        if not chunk:
            raise ValueError("Unexpected end of UnityFS file")
        destination.write(chunk)
        count -= len(chunk)


def rebuild_bundle(source_path, destination_path, spec, patches, restore):
    shift = 0
    with Path(source_path).open("rb") as source, Path(destination_path).open("xb") as destination:
        for pos, old_size, new_size, old_hash, new_hash, key in spec["regions"]:
            target = pos + shift if restore else pos
            count = target - source.tell()
            if count < 0:
                raise ValueError("Overlapping UnityFS segments")
            copy_range(source, destination, count)
            size, out_size = (new_size, old_size) if restore else (old_size, new_size)
            blob = source.read(size)
            expected, after = (new_hash, old_hash) if restore else (old_hash, new_hash)
            if hashlib.sha256(blob).hexdigest() != expected:
                raise ValueError("UnityFS source mismatch: " + key)
            delta = zlib.decompress((Path(patches) / key).read_bytes())
            if len(delta) != max(size, out_size):
                raise ValueError("UnityFS delta length mismatch")
            number = int.from_bytes(blob, "little") ^ int.from_bytes(delta, "little")
            result = number.to_bytes(out_size, "little")
            if hashlib.sha256(result).hexdigest() != after:
                raise ValueError("UnityFS output mismatch: " + key)
            destination.write(result)
            shift += new_size - old_size
        while chunk := source.read(1024 * 1024):
            destination.write(chunk)


def stage_names(payload, stages_file=None):
    """Return the ordered stage JSON filenames for a payload directory.

    stages.json is the single source of truth when present; without it the
    historical four-stage list is used so an older payload keeps installing.
    """
    payload = Path(payload)
    if stages_file is not None and Path(stages_file).is_file():
        entries = json.loads(Path(stages_file).read_text(encoding="utf-8"))
        entries = entries["stages"] if isinstance(entries, dict) else entries
        names = []
        for entry in entries:
            name = entry if isinstance(entry, str) else entry.get("file") or entry.get("name")
            if not name:
                raise ValueError("stages.json 条目缺少 file 名: %r" % (entry,))
            names.append(name)
        if not names:
            raise ValueError("stages.json 没有任何阶段")
        return names
    default = payload / "stages.json"
    if default.is_file():
        return stage_names(payload, default)
    names = [name for name in LEGACY_STAGES if (payload / name).is_file()]
    if not names:
        raise FileNotFoundError("payload 中既没有 stages.json，也没有历史 bundle 链: %s" % payload)
    return names


def load_chain(payload, stages_file=None):
    """Load [(stage filename, stage dict), ...] and validate the chain links."""
    payload = Path(payload)
    chain = []
    for name in stage_names(payload, stages_file):
        path = payload / name
        if not path.is_file():
            raise FileNotFoundError("缺少阶段文件: %s" % path)
        spec = json.loads(path.read_text(encoding="utf-8"))
        for key in ("file", "old", "new", "regions"):
            if key not in spec:
                raise ValueError("阶段 %s 缺少字段 %s" % (name, key))
        chain.append((name, spec))
    filename = chain[0][1]["file"]
    for name, spec in chain:
        if spec["file"] != filename:
            raise ValueError("阶段链目标文件不一致: %s -> %s" % (name, spec["file"]))
    for (prev_name, prev), (name, spec) in zip(chain, chain[1:]):
        if spec["old"] != prev["new"]:
            raise ValueError("阶段链哈希不连续: %s.new=%s != %s.old=%s" % (
                prev_name, prev["new"][:12], name, spec["old"][:12]))
    return chain
