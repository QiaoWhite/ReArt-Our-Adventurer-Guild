"""Turn magenta-background Doubao outputs into matted character tiles.

Chroma-key pipeline for doubao_npc_batch2 outputs:
  * key out the solid magenta background (hue based, insensitive to brightness),
  * despill magenta contamination on edge pixels,
  * trim, then write <Emotion>-00-doubao.png consumed by char_build.py.
Also erases the baked-in bottom-right Doubao watermark before keying.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

RAW = Path("F:/dsh-tmp/doubao/npc2")
GEN = Path("F:/dsh-tmp/guildwork/generated")
REVIEW = Path("F:/dsh-tmp/guildwork/review")
SPEC = Path("F:/dsh-tmp/guildwork/spec/characters.json")
CHARS = Path("F:/dsh-tmp/guildwork/assets/characters")


def remove_watermark(image):
    arr = np.array(image.convert("RGB"), dtype=np.uint8)
    height, width = arr.shape[:2]
    x0, x1 = int(width * 0.72), width
    y0, y1 = int(height * 0.95), height
    region = arr[y0:y1, x0:x1]
    # watermark is light grey text on whatever background; only treat clearly
    # desaturated dark-ish pixels as watermark so magenta stays untouched
    r = region[:, :, 0].astype(int)
    g = region[:, :, 1].astype(int)
    b = region[:, :, 2].astype(int)
    grey = (abs(r - g) < 40) & (abs(g - b) < 40) & (r < 235)
    if grey.any():
        rows = np.where(grey.any(axis=1))[0]
        cols = np.where(grey.any(axis=0))[0]
        if len(rows) and len(cols):
            top = y0 + rows.min() - 8
            bottom = y0 + rows.max() + 9
            left = x0 + cols.min() - 10
            right = x0 + cols.max() + 11
            arr[max(0, top):min(height, bottom), max(0, left):min(width, right)] = 255
    return Image.fromarray(arr)


def chroma_matte(image, hue_tolerance=0.10, sat_min=0.35):
    """Remove a solid magenta background with soft alpha edges."""
    rgb = np.asarray(image.convert("RGB"), dtype=np.float32) / 255.0
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    maximum = rgb.max(axis=2)
    minimum = rgb.min(axis=2)
    saturation = np.where(maximum > 1e-6, (maximum - minimum) / np.maximum(maximum, 1e-6), 0)
    # magenta: red and blue high, green low
    magenta = (r > g + 0.15) & (b > g + 0.15) & (saturation > sat_min)
    alpha = np.where(magenta, 0.0, 1.0).astype(np.float32)
    # despill: pull magenta cast out of edge pixels
    spill = np.clip((np.minimum(r, b) - g), 0, 1) * (~magenta) * 0.85
    rgb[:, :, 0] = np.clip(r - spill, 0, 1)
    rgb[:, :, 2] = np.clip(b - spill, 0, 1)
    # soften one-pixel rim using a small box blur on alpha
    from PIL import ImageFilter
    alpha_image = Image.fromarray((alpha * 255).astype(np.uint8))
    alpha = np.asarray(alpha_image.filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float32) / 255.0
    alpha = np.clip((alpha - 0.25) / 0.5, 0, 1)
    out = np.dstack([(rgb * 255).astype(np.uint8), (alpha * 255).astype(np.uint8)])
    return Image.fromarray(out, "RGBA")


def trim(image):
    box = image.getchannel("A").getbbox()
    return image.crop(box) if box else image


def main():
    characters = sys.argv[1].split(",") if len(sys.argv) > 1 else None
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    REVIEW.mkdir(parents=True, exist_ok=True)
    rows = {}
    for raw_path in sorted(RAW.glob("*.png")):
        character, _, group = raw_path.stem.partition("__")
        if characters and character not in characters:
            continue
        emotions = spec["characters"][character]["emotions"]
        base = group.rstrip("0123456789")
        if base not in emotions:
            print("skip", character, group)
            continue
        image = Image.open(raw_path).convert("RGB")
        cleaned = remove_watermark(image)
        matte = trim(chroma_matte(cleaned))
        out_dir = GEN / character
        out_dir.mkdir(parents=True, exist_ok=True)
        target = out_dir / ("%s-00-doubao.png" % base)
        matte.save(target)
        print("prep", character, group, "->", target.name, matte.size)
        rows.setdefault(character, []).append((group, cleaned, matte))
    for character, items in rows.items():
        cell_w, cell_h = 300, 620
        sheet = Image.new("RGB", (cell_w * 2 + 30, len(items) * (cell_h + 8) + 10), "#24232c")
        draw = ImageDraw.Draw(sheet)
        for index, (group, raw, matte) in enumerate(items):
            y = index * (cell_h + 8) + 6
            for column, image in enumerate((raw, matte)):
                thumb = image.copy()
                thumb.thumbnail((cell_w - 10, cell_h - 10), Image.Resampling.LANCZOS)
                x = 10 + column * cell_w
                if thumb.mode == "RGBA":
                    sheet.paste(thumb, (x, y), thumb)
                else:
                    sheet.paste(thumb, (x, y))
            draw.text((14, y + cell_h - 18), group, fill="#ffe9c4")
        path = REVIEW / ("doubao2-%s.jpg" % character)
        sheet.save(path, quality=90)
        print("sheet", path)
    print("processed", sum(len(v) for v in rows.values()))


if __name__ == "__main__":
    main()
