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


def matte_white(image, threshold=246, feather=30):
    """Cut the figure out of a near-white background.

    Only pixels whose darkest channel is above the threshold are treated as
    background, and only when connected to the border.  White clothing and pale
    skin inside the silhouette are enclosed by ink lines, so they survive the
    flood fill (a colour-similarity matte leaks into them instead).
    """
    rgb = np.asarray(image.convert("RGB"), dtype=np.float32)
    height, width = rgb.shape[:2]
    near_white = np.min(rgb, axis=2) > threshold
    visited = np.zeros((height, width), dtype=bool)
    queue = deque()
    for x in range(width):
        for y in (0, height - 1):
            if near_white[y, x]:
                queue.append((y, x))
    for y in range(height):
        for x in (0, width - 1):
            if near_white[y, x]:
                queue.append((y, x))
    while queue:
        y, x = queue.popleft()
        if visited[y, x]:
            continue
        visited[y, x] = True
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= ny < height and 0 <= nx < width and not visited[ny, nx] and near_white[ny, nx]:
                queue.append((ny, nx))
    alpha = np.where(visited, 0.0, 1.0).astype(np.float32)
    # soft ramp only for the anti-aliased rim next to the background; interior
    # bright pixels (pale skin, white blouse) must stay fully opaque
    adjacent = np.zeros((height, width), dtype=bool)
    adjacent[1:, :] |= visited[:-1, :]
    adjacent[:-1, :] |= visited[1:, :]
    adjacent[:, 1:] |= visited[:, :-1]
    adjacent[:, :-1] |= visited[:, 1:]
    rim = (~visited) & adjacent & (np.min(rgb, axis=2) > threshold - feather)
    if rim.any():
        lum = np.min(rgb, axis=2)
        alpha[rim] = np.clip((threshold - lum[rim]) / feather, 0.0, 1.0)
    # discard light grey ground shadows only in the very bottom strip
    saturation = rgb.max(axis=2) - rgb.min(axis=2)
    luminance = rgb.mean(axis=2)
    shadow = (saturation < 22) & (luminance > 150) & (np.arange(height)[:, None] > height * 0.93)
    alpha = np.where(shadow & (alpha < 0.9), 0.0, alpha)
    safe = np.maximum(alpha, 0.06)[:, :, None]
    fg = (rgb - (1.0 - alpha[:, :, None]) * 255.0) / safe
    return Image.fromarray(np.dstack([np.clip(fg, 0, 255), np.clip(alpha * 255, 0, 255)]).astype(np.uint8), "RGBA")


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
        if base not in emotions:
            # groups like "StandardSprite" reuse the closest emotion art through
            # char_build's fallback; do not emit a separate file that could
            # overwrite the real emotion image.
            print("skip group", character, group, flush=True)
            continue
        emotion = base
        image = Image.open(raw_path).convert("RGB")
        clean = remove_watermark(image)
        matte = trim(matte_white(clean))
        out_dir = GEN / character
        out_dir.mkdir(parents=True, exist_ok=True)
        target = out_dir / ("%s-00-doubao.png" % emotion)
        matte.save(target)
        processed += 1
        original = None
        try:
            meta = json.loads((CHARS / character / "character.json").read_text(encoding="utf-8"))
            if group in meta["groups"]:
                original_path = CHARS / character / "sprites" / (meta["groups"][group][0] + ".png")
                if original_path.is_file():
                    original = Image.open(original_path).convert("RGBA")
        except Exception:
            original = None
        sheet_rows.setdefault(character, []).append((group, original, matte))
        print("prep", character, group, "->", target.name, matte.size, flush=True)
    for character, rows in sheet_rows.items():
        cell_w, cell_h = 260, 520
        sheet = Image.new("RGB", (cell_w * 4 + 40, len(rows) * (cell_h + 8) + 10), "#22212a")
        draw = ImageDraw.Draw(sheet)
        for index, (group, original, generated) in enumerate(rows):
            y = index * (cell_h + 8) + 6
            for column, image in enumerate((original, generated)):
                if image is None:
                    continue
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