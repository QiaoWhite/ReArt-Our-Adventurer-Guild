"""Build QC contact sheets for an NPC artwork batch.

  --gen Fiola       raw generation vs matte side by side (one row per emotion)
  --after Fiola     original tile vs installed tile, read straight from the
                    clean copy and the build copy bundle
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw

import guild_assets as ga

CLEAN = Path("F:/dsh-tmp/guild-clean/Our Adventuring Guild_Data")
BUILD = Path("F:/dsh-tmp/build-game/Our Adventuring Guild_Data")
GEN = Path("F:/dsh-tmp/guildwork/generated")
CHARS = Path("F:/dsh-tmp/guildwork/assets/characters")
RELEASE = Path(__file__).resolve().parents[1] / "Release"


def load_groups(character):
    meta = json.loads((CHARS / character / "character.json").read_text())
    return meta["atlas"], meta["groups"]


def gen_sheet(character, attempts=2, cell=(150, 300)):
    atlas, groups = load_groups(character)
    rows = []
    gen_dir = GEN / character
    for group, sprites in groups.items():
        base = group.rstrip("0123456789")
        files = sorted(gen_dir.glob(base + "-*.png"))
        cuts = [f for f in files if not f.name.endswith("-raw.png")]
        raws = {f.name.replace("-raw.png", ".png"): f for f in files if f.name.endswith("-raw.png")}
        row = []
        for cut in cuts[:attempts]:
            raw = raws.get(cut.name)
            row.append((raw, cut))
        rows.append((group, row))
    width = 4 * cell[0] * 2 + 60
    height = len(rows) * cell[1] + 20
    sheet = Image.new("RGB", (width, height), "#24232c")
    draw = ImageDraw.Draw(sheet)
    for r, (group, row) in enumerate(rows):
        y = r * cell[1] + 16
        draw.text((8, y - 12), group, fill="#ffe9c4")
        for c, (raw, cut) in enumerate(row):
            for k, path in enumerate((raw, cut)):
                if path is None or not path.is_file():
                    continue
                image = Image.open(path).convert("RGBA")
                image.thumbnail((cell[0] - 8, cell[1] - 12), Image.Resampling.LANCZOS)
                x = 110 + (c * 2 + k) * cell[0] + (cell[0] - image.width) // 2
                sheet.paste(image, (x, y + (cell[1] - 12 - image.height) // 2), image)
    out = RELEASE / ("NPC-%s-Gen.jpg" % character)
    sheet.save(out, quality=92)
    print("wrote", out)
    return out


def atlas_tiles(bundle_path, atlas_name):
    archive = ga.Archive(bundle_path)
    infos = ga.atlas_info(archive.env(), {atlas_name})
    info = infos[atlas_name]
    cache = {}
    tiles = {}
    for sprite in info["sprites"]:
        page, record = ga.read_texture(archive, info["pages"][sprite["page"]], cache)
        tiles[sprite["name"]] = ga.sprite_rect_crop(page, sprite)
    return tiles


def after_sheet(character):
    atlas, groups = load_groups(character)
    before = atlas_tiles(ga.main_bundle(CLEAN), atlas)
    after = atlas_tiles(ga.main_bundle(BUILD), atlas)
    cell = (150, 300)
    rows = list(groups.items())
    sheet = Image.new("RGB", (4 * cell[0] + 220, len(rows) * cell[1] + 20), "#24232c")
    draw = ImageDraw.Draw(sheet)
    for r, (group, sprites) in enumerate(rows):
        y = r * cell[1] + 16
        draw.text((8, y - 12), group, fill="#ffe9c4")
        for c, name in enumerate(sprites[:3]):
            for k, tiles in enumerate((before, after)):
                image = tiles.get(name)
                if image is None:
                    continue
                image = image.copy()
                image.thumbnail((cell[0] - 8, cell[1] - 14), Image.Resampling.LANCZOS)
                x = 110 + (c * 2 + k) * cell[0] + (cell[0] - image.width) // 2
                sheet.paste(image, (x, y + (cell[1] - 14 - image.height) // 2), image)
        draw.text((110, y + cell[1] - 16), "before", fill="#9fb4d8")
        draw.text((110 + cell[0], y + cell[1] - 16), "after", fill="#9fd8a8")
    out = RELEASE / ("NPC-%s-Readback.jpg" % character)
    sheet.save(out, quality=92)
    print("wrote", out)
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--gen")
    parser.add_argument("--after")
    args = parser.parse_args()
    RELEASE.mkdir(parents=True, exist_ok=True)
    if args.gen:
        gen_sheet(args.gen)
    if args.after:
        after_sheet(args.after)
