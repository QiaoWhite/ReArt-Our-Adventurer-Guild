"""Export sprite atlases from the bundled or top-level Unity assets.

Usage:
  python export_atlas.py --out DIR --source clean|installed --bundle main
  python export_atlas.py --out DIR --source clean --assets resources.assets --atlas ClassesSpriteAtlas
  python export_atlas.py --inventory OUT.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import UnityPy
from PIL import Image, ImageDraw

import guild_assets as ga

CLEAN = Path("F:/dsh-tmp/guild-clean")
INSTALLED = ga.DATA


class TopLevel:
    """Texture access for one serialized .assets file inside the data folder."""

    def __init__(self, data_root, name):
        self.root = Path(data_root)
        self.name = name
        self.env = UnityPy.load(str(self.root / name))
        self._cache = {}

    def read_texture(self, texture):
        record = ga.texture_record(texture)
        key = (record["stream"], record["offset"], record["size"])
        if key in self._cache:
            return self._cache[key], record
        with (self.root / record["stream"]).open("rb") as src:
            src.seek(record["offset"])
            raw = src.read(record["size"])
        image = ga.decode_bytes(raw, record)
        self._cache[key] = image
        return image, record


def atlas_metadata(info):
    return {
        "pages": {
            name: {
                "width": tex.m_Width,
                "height": tex.m_Height,
                "format": int(tex.m_TextureFormat),
                "mips": tex.m_MipCount,
            }
            for name, tex in info["pages"].items()
        },
        "sprites": [
            {
                "name": sprite["name"],
                "page": sprite["page"],
                "rect": list(sprite["rect"]),
                "pivot": list(sprite["pivot"]),
                "ppu": sprite["ppu"],
                "bones": len(sprite["bones"]),
            }
            for sprite in info["sprites"]
        ],
    }


def export_atlas(info, out_dir, page_loader, cache):
    """Write page PNGs, sprite crops, metadata and a contact sheet."""
    out = Path(out_dir)
    (out / "pages").mkdir(parents=True, exist_ok=True)
    (out / "sprites").mkdir(parents=True, exist_ok=True)
    page_images = {}
    for page_name, tex in info["pages"].items():
        image, _ = page_loader(tex, cache)
        page_images[page_name] = image
        image.save(out / "pages" / (page_name.replace("|", "_") + ".png"))
    thumbs = []
    for sprite in info["sprites"]:
        page = page_images.get(sprite["page"])
        if page is None:
            continue
        tile = ga.sprite_rect_crop(page, sprite)
        tile.save(out / "sprites" / (sprite["name"] + ".png"))
        thumbs.append((sprite["name"], tile))
    (out / "atlas.json").write_text(json.dumps(atlas_metadata(info), indent=1))
    # Contact sheet: downscaled sprites in a grid with their names.
    if thumbs:
        cols = min(6, len(thumbs))
        rows = (len(thumbs) + cols - 1) // cols
        cell = 220
        sheet = Image.new("RGB", (cols * cell, rows * (cell + 18)), "#2b2b36")
        draw = ImageDraw.Draw(sheet)
        for index, (name, tile) in enumerate(thumbs):
            col, row = index % cols, index // cols
            thumb = tile.copy()
            thumb.thumbnail((cell - 8, cell - 8), Image.Resampling.LANCZOS)
            x = col * cell + (cell - thumb.width) // 2
            y = row * (cell + 18) + (cell - thumb.height) // 2
            if thumb.mode == "RGBA":
                sheet.paste(thumb, (x, y), thumb)
            else:
                sheet.paste(thumb, (x, y))
            draw.text((col * cell + 4, row * (cell + 18) + cell + 3), name[:34], fill="#f0e6d2")
        sheet.save(out / "sheet.jpg", quality=92)
    return len(thumbs)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--source", choices=["clean", "installed"], default="clean")
    parser.add_argument("--bundle", choices=["main", "dlc", "none"], default="main")
    parser.add_argument("--assets", default=None, help="comma separated .assets file names")
    parser.add_argument("--atlas", default=None, help="comma separated atlas names")
    parser.add_argument("--inventory", type=Path, default=None)
    args = parser.parse_args()
    data_root = CLEAN / "Our Adventuring Guild_Data" if args.source == "clean" else INSTALLED
    wanted = set(args.atlas.split(",")) if args.atlas else None
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    inventory = {}
    if args.bundle != "none":
        path = ga.main_bundle(data_root) if args.bundle == "main" else ga.dlc_bundle(data_root)
        archive = ga.Archive(path)
        infos = ga.atlas_info(archive.env(), wanted)
        cache = {}
        for name, info in sorted(infos.items()):
            loader = lambda tex, c: ga.read_texture(archive, tex, c)
            count = export_atlas(info, out / name, loader, cache)
            inventory[name] = {
                "source": path.name,
                "pages": list(info["pages"]),
                "sprites": len(info["sprites"]),
                "sprites_with_bones": sum(1 for s in info["sprites"] if s["bones"]),
            }
            print(name, count, "sprites", flush=True)
    if args.assets:
        for asset_name in args.assets.split(","):
            accessor = TopLevel(data_root, asset_name)
            infos = ga.atlas_info(accessor.env, wanted)
            cache = {}
            for name, info in sorted(infos.items()):
                loader = lambda tex, c, a=accessor: a.read_texture(tex)
                count = export_atlas(info, out / name, loader, cache)
                inventory[name] = {
                    "source": asset_name,
                    "pages": list(info["pages"]),
                    "sprites": len(info["sprites"]),
                    "sprites_with_bones": sum(1 for s in info["sprites"] if s["bones"]),
                }
                print(asset_name, name, count, "sprites", flush=True)
    if args.inventory:
        args.inventory.write_text(json.dumps(inventory, indent=1))
    print("atlases", len(inventory))


if __name__ == "__main__":
    main()
