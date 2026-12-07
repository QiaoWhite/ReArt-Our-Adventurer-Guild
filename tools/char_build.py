"""Compile an explicit per-frame NPC plan on a disposable game and payload copy."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import tempfile

from PIL import Image

import char_art
import guild_assets as ga
from bundle_install import rebuild_bundle

REPO = Path(__file__).resolve().parents[1]
DATA = "Our Adventuring Guild_Data"

def file_hash(path):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()

def load_frames(path, requested):
    document = json.loads(path.read_text(encoding="utf-8-sig"))
    plans = {}
    for name in requested:
        item = document[name]
        frames = {}
        expected = [frame for group in item["groups"].values() for frame in group]
        if len(set(expected)) != len(expected) or set(expected) != set(item["frames"]):
            raise ValueError("Incomplete or duplicate source frame in " + name)
        for frame, rel in item["frames"].items():
            source = (path.parent / rel).resolve()
            source.relative_to(path.parent.resolve())
            with Image.open(source) as handle:
                if handle.mode != "RGBA" or not handle.getchannel("A").getbbox():
                    raise ValueError("Expected nonempty RGBA source for " + frame)
                frames[frame] = handle.copy()
        for group, sprites in item["groups"].items():
            hashes = {hashlib.sha256(frames[frame].tobytes()).digest() for frame in sprites}
            if len(hashes) != len(sprites):
                raise ValueError(f"Repeated frames in {name}/{group}")
        plans[name] = (item["atlas"], frames)
    return plans

def top_level_index(wanted):
    locations = {}
    with (REPO / "Handoff/base-assets.csv").open(newline="", encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            if row["type"] == "SpriteAtlas" and row["name"] in wanted:
                locations.setdefault(row["file"], set()).add(row["name"])
    return locations

def verify_old_ranges(data, manifest):
    files = {}
    for record in manifest:
        files.setdefault(record[1], []).append(record)
    for name, records in files.items():
        with (data / name).open("rb") as handle:
            for label, _, offset, count, _, current, _ in records:
                handle.seek(offset)
                if char_art.sha(handle.read(count)) != current:
                    raise ValueError("Build copy does not match payload: " + label)

def build(args):
    data = args.game.resolve() / DATA
    workspace = args.workspace.resolve()
    payload = workspace / "payload"
    stages_file = workspace / "stages.json"
    if data == REPO.parent / DATA or workspace == REPO / "tools":
        raise ValueError("Use a disposable build copy and a disposable payload workspace")
    stage_name = f"bundle-{args.batch}.json"
    stage = payload / stage_name
    stages = json.loads(stages_file.read_text(encoding="utf-8-sig"))
    if stage_name in stages["stages"] or stage.exists():
        raise ValueError("Stage name already exists: " + stage_name)
    bundle = ga.main_bundle(data)
    source = json.loads((payload / stages["stages"][-1]).read_text())
    if file_hash(bundle) != source["new"]:
        raise ValueError("Build copy does not contain the last registered bundle")
    manifest = json.loads((payload / "manifest.json").read_text())
    legacy = json.loads((payload / "legacy.json").read_text())
    verify_old_ranges(data, manifest)
    plans = load_frames(args.frame_plan.resolve(), args.characters.split(","))
    atlases = {atlas for atlas, _ in plans.values()}
    frames = {}
    for _, images in plans.values():
        if frames.keys() & images.keys():
            raise ValueError("The selected characters share frame names")
        frames.update(images)
    # All writes are confined to the disposable workspace until verification.
    with tempfile.TemporaryDirectory(dir=bundle.parent) as tmp:
        temp = Path(tmp)
        spec = char_art.build_bundle_stage(
            bundle, frames, stage, args.batch + "-block-", atlas_names=atlases,
            patches_dir=payload / "patches", old_hash=source["new"],
        )
        encoded = temp / "encoded.bundle"
        recovered = temp / "recovered.bundle"
        rebuild_bundle(bundle, encoded, spec, payload / "patches", False)
        spec["new"] = file_hash(encoded)
        archive = ga.Archive(encoded)
        for label, path_id, expected, offset, length in spec["assets"]:
            if char_art.sha(archive.read(offset, offset + length)) != expected:
                raise ValueError(f"Readback hash mismatch for {label}/{path_id}")
        rebuild_bundle(encoded, recovered, spec, payload / "patches", True)
        if file_hash(recovered) != spec["old"]:
            raise ValueError("Bundle did not round-trip")
        for container, in_file in top_level_index(atlases).items():
            selected = {
                name: art for atlas, sprites in plans.values() if atlas in in_file
                for name, art in sprites.items()
            }
            target = char_art.AssetsFile(data, container, in_file)
            rows = target.build(selected, payload, manifest, legacy)
            char_art.apply_rows(data, manifest, rows)
        char_art.save_payload(payload, manifest, legacy)
        verify_old_ranges(data, manifest)
        os.replace(encoded, bundle)
        stage.write_text(json.dumps(spec))
        stages["stages"].append(stage_name)
        stages_file.write_text(json.dumps(stages, indent=1))
    print(json.dumps({"batch": args.batch, "frames": len(frames),
                      "regions": len(spec["regions"]), "new_bundle": spec["new"]}))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--characters", required=True)
    parser.add_argument("--game", type=Path, required=True)
    parser.add_argument("--frame-plan", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--batch", required=True)
    args = parser.parse_args()
    if not args.batch.replace("-", "").isalnum():
        parser.error("Batch must consist of letters, digits and hyphens")
    build(args)
