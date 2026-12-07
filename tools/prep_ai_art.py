"""Turn Doubao outputs into matted, watermark-free character tiles.

Each raw image is produced from an original sprite reference, so the framing
already matches the game tile.  This script removes the baked-in Doubao
watermark in the bottom-right corner, cuts the white background to alpha and
writes an RGBA tile into the generated/<Character>/ folder consumed by
char_build.py (file pattern <Emotion>-00-doubao.png).
"""
from __future__ import annotations

import json
import re
import sys
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

RAW = Path("F:/dsh-tmp/doubao/npc")
GEN = Path("F:/dsh-tmp/guildwork/generated")
REVIEW = Path("F:/dsh-tmp/guildwork/review")
SPEC = Path("F:/dsh-tmp/guildwork/spec/characters.json")
CHARS = Path("F:/dsh-tmp/guildwork/assets/characters")


def remove_watermark(rgb):
    """Erase the bottom-right '豆包 AI 生成' watermark to white."""
    arr = np.array(rgb, dtype=np.uint8)
    height, width = arr.shape[:2]
    x0, x1 = int(width * 0.72), width
    y0, y1 = int(height * 0.955), height
    region = arr[y0:y1, x0:x1]
    dark = np.min(region, axis=2) < 238
    if dark.any():
        rows = np.where(dark.any(axis=1))[0]
        cols = np.where(dark.any(axis=0))[0]
        if len(rows) and len(cols):
            top = y0 + rows.min() - 6
            bottom = y0 + rows.max() + 7
            left = x0 + cols.min() - 8
            right = x0 + cols.max() + 9
            arr[max(0, top):min(height, bottom), max(0, left):min(width, right)] = 255
    return Image.fromarray(arr)


def matte_white(image, background_tolerance=30, feather=34):
    """Cut the figure out of a near-white generated background.

    The border ring defines the background colour; a flood fill with a generous
    colour tolerance removes the whole background (including subtle gradients),
    edge pixels get a soft alpha ramp, and light grey drop shadows near the
    bottom are discarded so the sprite composites cleanly over any scene.
    """
    rgb = np.asarray(image.convert("RGB"), dtype=np.float32)
    height, width = rgb.shape[:2]
    border = np.concatenate([
        rgb[0, :, :], rgb[-1, :, :], rgb[:, 0, :], rgb[:, -1, :]])
    background = np.median(border, axis=0)
    distance = np.max(np.abs(rgb - background), axis=2)
    background_mask = np.zeros((height, width), dtype=bool)
    queue = deque()
    for x in range(width):
        for y in (0, height - 1):
            if distance[y, x] <= background_tolerance:
                queue.append((y, x))
    for y in range(height):
        for x in (0, width - 1):
            if distance[y, x] <= background_tolerance:
                queue.append((y, x))
    while queue:
        y, x = queue.popleft()
        if background_mask[y, x]:
            continue
        background_mask[y, x] = True
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= ny < height and 0 <= nx < width and not background_mask[ny, nx] \
                    and distance[ny, nx] <= background_tolerance:
                queue.append((ny, nx))
    alpha = np.where(background_mask, 0.0, 1.0).astype(np.float32)
    # soft ramp on the boundary band
    edge = (~background_mask) & (distance <= background_tolerance + feather)
    alpha[edge] = np.clip((distance[edge] - background_tolerance) / feather, 0.0, 1.0)
    # discard light grey floor shadows near the bottom edge
    saturation = rgb.max(axis=2) - rgb.min(axis=2)
    luminance = rgb.mean(axis=2)
    shadow = (saturation < 26) & (luminance > 120) & (np.arange(height)[:, None] > height * 0.9)
    alpha = np.where(shadow & (alpha < 0.85), 0.0, alpha)
    # erode one pixel to kill the white fringe
    from PIL import ImageFilter
    alpha_image = Image.fromarray((np.clip(alpha, 0, 1) * 255).astype(np.uint8))
    eroded = np.asarray(alpha_image.filter(ImageFilter.MinFilter(3)), dtype=np.float32) / 255.0
    alpha = np.where(alpha < 0.02, 0.0, np.minimum(alpha, eroded + 0.15))
    safe = np.maximum(alpha, 0.08)[:, :, None]
    fg = (rgb - (1.0 - alpha[:, :, None]) * background) / safe
    out = np.dstack([np.clip(fg, 0, 255), np.clip(alpha * 255, 0, 255)]).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def trim(image):
    box = image.getchannel("A").getbbox()
    return image.crop(box) if box else image


def emotion_for(character, base, emotions):
    if base in emotions:
        return base
    if "Normal" in emotions:
        return "Normal"
    return next(iter(emotions))


def main():
    characters = sys.argv[1].split(",") if len(sys.argv) > 1 else None
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    REVIEW.mkdir(parents=True, exist_ok=True)
    processed = 0
    sheet_rows = {}
    for raw_path in sorted(RAW.glob("*.png")):
        character, _, group = raw_path.stem.partition("__")
        if characters and character not in characters:
            continue
        if not group:
            continue
        emotions = spec["characters"][character]["emotions"]
        base = re.sub(r"\d+$", "", group) or group
        emotion = emotion_for(character, base, emotions)
        image = Image.open(raw_path).convert("RGB")
        clean = remove_watermark(image)
        matte = trim(matte_white(clean))
        out_dir = GEN / character
        out_dir.mkdir(parents=True, exist_ok=True)
        target = out_dir / ("%s-00-doubao.png" % emotion)
        if target.exists() and target.stat().st_size > 0:
            # keep the newest generation but log the overwrite
            pass
        matte.save(target)
        processed += 1
        sheet_rows.setdefault(character, []).append((group, image, matte))
        print("prep", character, group, "->", target.name, matte.size, flush=True)
    for character, rows in sheet_rows.items():
        cell_w, cell_h = 260, 520
        sheet = Image.new("RGB", (cell_w * 4 + 40, len(rows) * (cell_h + 8) + 10), "#22212a")
        draw = ImageDraw.Draw(sheet)
        for index, (group, original, generated) in enumerate(rows):
            y = index * (cell_h + 8) + 6
            for column, image in enumerate((original, generated)):
                thumb = image.copy()
                thumb.thumbnail((cell_w - 8, cell_h - 8), Image.Resampling.LANCZOS)
                x = 10 + column * cell_w
                if thumb.mode == "RGBA":
                    sheet.paste(thumb, (x, y), thumb)
                else:
                    sheet.paste(thumb, (x, y))
            draw.text((14 + 2 * cell_w, y + cell_h - 16), group[:30], fill="#ffe9c4")
        sheet.save(REVIEW / ("doubao-%s.jpg" % character), quality=90)
        print("sheet", REVIEW / ("doubao-%s.jpg" % character), flush=True)
    print("processed", processed)


if __name__ == "__main__":
    main()