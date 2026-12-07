"""Assemble generated dialogue artwork into an installable art batch.

For one character:
  * group the atlas sprites into emotion groups (Fiola_Normal01..04);
  * pick one generated, matted image per emotion and paint it into the first
    frame tile; the remaining frames sample inset rects of that tile so the
    payload stays one tile per emotion;
  * patch the top-level .assets copy of the atlas (manifest rows) and append a
    reversible UnityFS stage to the bundle chain;
  * apply both to the build copy so the next batch starts from the new state.

Usage:
  python char_build.py --character Fiola --game F:/dsh-tmp/build-game       --gen F:/dsh-tmp/guildwork/generated/Fiola --batch characters-01
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import zlib
from pathlib import Path

from PIL import Image

import char_art
import guild_assets as ga

REPO = Path(__file__).resolve().parents[1]
GAME = REPO.parent
SPEC = Path("F:/dsh-tmp/guildwork/spec/characters.json")
BASE_INDEX = REPO / "Handoff" / "base-assets.csv"
PAYLOAD = REPO / "tools" / "payload"
STAGES = REPO / "tools" / "stages.json"
INSETS = [2, 4, 6]


def load_base_index():
    import csv

    index = {}
    with BASE_INDEX.open(newline="", encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            index.setdefault(row["name"], []).append(row)
    return index


def group_sprites(names, character):
    groups = {}
    for name in names:
        stripped = name
        for prefix in (character, character.replace("_", ""), character + "SpriteAtlas"):
            if stripped.startswith(prefix):
                stripped = stripped[len(prefix):]
                break
        stripped = stripped.lstrip("_")
        match = re.match(r"^(.*?)(\d*)$", stripped)
        base = match.group(1) or stripped
        base = re.sub(r"\d+$", "", base) or base
        number = int(match.group(2)) if match.group(2) else 0
        groups.setdefault(base, []).append((number, name))
    return {base: [name for _n, name in sorted(items)] for base, items in groups.items()}


def pick_image(gen_dir, emotion, choice=None):
    gen_dir = Path(gen_dir)
    if choice and emotion in choice:
        return Path(choice[emotion])
    candidates = sorted(gen_dir.glob(emotion + "-*.png"))
    candidates = [c for c in candidates if not c.name.endswith("-raw.png")]
    if not candidates:
        raise FileNotFoundError("no generated image for %s in %s" % (emotion, gen_dir))
    return candidates[0]


def assemble(character, gen_dir, choice=None):
    spec = json.loads(SPEC.read_text())
    data = spec["characters"][character]
    emotions = data["emotions"]
    meta_path = Path("F:/dsh-tmp/guildwork/assets/characters") / character / "character.json"
    atlas = data.get("atlas")
    if meta_path.is_file():
        meta = json.loads(meta_path.read_text())
        atlas = atlas or meta.get("atlas")
        groups = {}
        for group_name, sprites in meta["groups"].items():
            base = re.sub(r"\d+$", "", group_name) or group_name
            groups[base] = list(sprites)
    else:  # fall back to the atlas metadata exported earlier
        names = None
        for base in (Path("F:/dsh-tmp/guildwork/assets/design"),
                     Path("F:/dsh-tmp/guildwork/assets/installed")):
            candidate = base / atlas / "atlas.json"
            if candidate.is_file():
                names = [s["name"] for s in json.loads(candidate.read_text())["sprites"]
                         if not s["name"].startswith("Ebene")]
                break
        if names is None:
            raise FileNotFoundError("atlas metadata for %s" % atlas)
        groups = group_sprites(names, character)
    artworks = {}
    share = {}
    report = {}
    for base, frames in groups.items():
        emotion = base if base in emotions else ("Normal" if "Normal" in emotions else next(iter(emotions)))
        image = Image.open(pick_image(gen_dir, emotion, choice)).convert("RGBA")
        for frame in frames:
            artworks[frame] = image
        report.setdefault(emotion, []).extend(frames)
    return {"atlas": atlas, "artworks": artworks, "share": share, "groups": report,
            "framing": data.get("framing", "full body, standing")}


def top_level_containers(atlas):
    index = load_base_index()
    files = []
    for row in index.get(atlas, []):
        if row.get("type") == "SpriteAtlas" and row.get("file") and row["file"] not in files:
            files.append(row["file"])
    return files


def build(characters, game, gen_root, batch, choice=None, do_top=True, do_bundle=True):
    """Assemble one installable batch from one or more characters.

    characters may be a single name or a list; all characters share one UnityFS
    stage so the chain stays short and the 710 MB rebuild happens once.
    """
    if isinstance(characters, str):
        characters = [characters]
    game = Path(game)
    data = game / "Our Adventuring Guild_Data"
    manifest = json.loads((PAYLOAD / "manifest.json").read_text())
    legacy = json.loads((PAYLOAD / "legacy.json").read_text())
    result = {"batch": batch, "characters": characters, "per_character": {}}
    artworks = {}
    share = {}
    atlas_names = set()
    top_rows = 0
    if do_top:
        for character in characters:
            gen_dir = Path(gen_root) / character if Path(gen_root, character).is_dir() else Path(gen_root)
            plan = assemble(character, gen_dir, (choice or {}).get(character))
            atlas_names.add(plan["atlas"])
            rows_all = []
            for assets_file in top_level_containers(plan["atlas"]):
                target = char_art.AssetsFile(data, assets_file, {plan["atlas"]})
                if not target.index:
                    continue
                rows = target.build(plan["artworks"], PAYLOAD, manifest, legacy, plan["share"])
                rows_all.extend(rows)
            char_art.apply_rows(data, manifest, rows_all)
            char_art.save_payload(PAYLOAD, manifest, legacy)
            top_rows += len(rows_all)
            result["per_character"][character] = {
                "atlas": plan["atlas"],
                "groups": {k: len(v) for k, v in plan["groups"].items()},
                "top_level_rows": len(rows_all),
            }
        result["top_level_rows"] = top_rows
    if do_bundle:
        for character in characters:
            gen_dir = Path(gen_root) / character if Path(gen_root, character).is_dir() else Path(gen_root)
            plan = assemble(character, gen_dir, (choice or {}).get(character))
            atlas_names.add(plan["atlas"])
            overlap = set(plan["artworks"]) & set(artworks)
            if overlap:
                raise ValueError("duplicate sprite names across characters: %s" % list(overlap)[:5])
            artworks.update(plan["artworks"])
            share.update(plan["share"])
            result["per_character"].setdefault(character, {})["groups"] = {
                k: len(v) for k, v in plan["groups"].items()}
        bundle = ga.main_bundle(data)
        stage_name = "bundle-%s.json" % batch
        stage_path = PAYLOAD / stage_name
        prefix = batch + "-block-"
        old_hash = None
        stages_doc = json.loads(STAGES.read_text()) if STAGES.is_file() else {"version": 1, "stages": []}
        if isinstance(stages_doc, list):
            stages_doc = {"version": 1, "stages": stages_doc}
        chain_names = stages_doc["stages"]
        if chain_names:
            tail = json.loads((PAYLOAD / chain_names[-1]).read_text())
            old_hash = tail["new"]
        chain_source = stages_doc
        spec = char_art.build_bundle_stage(
            bundle, artworks, stage_path, prefix,
            atlas_names=atlas_names, share=share,
            patches_dir=PAYLOAD / "patches", old_hash=old_hash)
        tmp = data / "staging.bundle"
        if tmp.exists():
            tmp.unlink()
        from bundle_install import rebuild_bundle
        import hashlib

        rebuild_bundle(bundle, tmp, spec, PAYLOAD / "patches", False)
        with tmp.open("rb") as stream:
            new_hash = hashlib.file_digest(stream, "sha256").hexdigest()
        spec["new"] = new_hash
        stage_path.write_text(json.dumps(spec))
        if new_hash != spec["new"]:
            raise ValueError("stage materialisation hash mismatch")
        bundle.unlink()
        tmp.rename(bundle)
        chain_names = [n for n in chain_names if n != stage_name] + [stage_name]
        chain_source["stages"] = chain_names
        STAGES.write_text(json.dumps(chain_source, indent=1, ensure_ascii=False))
        result.update({"stage": stage_name, "stage_assets": len(spec["assets"]),
                       "stage_regions": len(spec["regions"]), "new_bundle": new_hash,
                       "artworks": len(artworks)})
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--character", default=None)
    parser.add_argument("--characters", default=None)
    parser.add_argument("--game", default="F:/dsh-tmp/build-game")
    parser.add_argument("--gen", required=True)
    parser.add_argument("--batch", required=True)
    parser.add_argument("--choice", type=Path, default=None,
                        help="JSON mapping emotion -> chosen image path")
    parser.add_argument("--no-top", action="store_true")
    parser.add_argument("--no-bundle", action="store_true")
    args = parser.parse_args()
    choice = json.loads(args.choice.read_text()) if args.choice else None
    characters = args.characters.split(",") if args.characters else args.character
    report = build(characters, args.game, args.gen, args.batch, choice,
                   not args.no_top, not args.no_bundle)
    print(json.dumps(report, indent=1, ensure_ascii=False))