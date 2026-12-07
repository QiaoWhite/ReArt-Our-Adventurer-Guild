"""Split a 3-pose character sheet into matted, white-background-free tiles."""
from __future__ import annotations

import argparse
import json
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

OUT = Path("F:/dsh-tmp/doubao/cells")


def matte_white(image, threshold=246, feather=30):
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
    adjacent = np.zeros((height, width), dtype=bool)
    adjacent[1:, :] |= visited[:-1, :]
    adjacent[:-1, :] |= visited[1:, :]
    adjacent[:, 1:] |= visited[:, :-1]
    adjacent[:, :-1] |= visited[:, 1:]
    rim = (~visited) & adjacent & (np.min(rgb, axis=2) > threshold - feather)
    if rim.any():
        lum = np.min(rgb, axis=2)
        alpha[rim] = np.clip((threshold - lum[rim]) / feather, 0.0, 1.0)
    safe = np.maximum(alpha, 0.06)[:, :, None]
    fg = (rgb - (1.0 - alpha[:, :, None]) * 255.0) / safe
    return Image.fromarray(np.dstack([np.clip(fg, 0, 255), np.clip(alpha * 255, 0, 255)]).astype(np.uint8), "RGBA")


def remove_watermark(image):
    """Erase the bottom-right Doubao watermark before splitting."""
    arr = np.array(image.convert("RGB"), dtype=np.uint8)
    height, width = arr.shape[:2]
    x0, x1 = int(width * 0.88), width
    y0, y1 = int(height * 0.94), height
    region = arr[y0:y1, x0:x1]
    r = region[:, :, 0].astype(int)
    g = region[:, :, 1].astype(int)
    b = region[:, :, 2].astype(int)
    grey = (abs(r - g) < 45) & (abs(g - b) < 45) & (r < 235)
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


def ink_profile(image):
    rgb = np.asarray(image.convert("RGB"), dtype=np.int16)
    ink = (np.min(rgb, axis=2) < 240)
    return ink.any(axis=0)


def split_columns(image):
    profile = ink_profile(image)
    width = len(profile)
    gaps = []
    start = None
    for x, has_ink in enumerate(profile):
        if not has_ink and start is None:
            start = x
        elif has_ink and start is not None:
            gaps.append((start, x))
            start = None
    if start is not None:
        gaps.append((start, width))
    inner = [g for g in gaps if g[0] > width * 0.02 and g[1] < width * 0.98]
    inner.sort(key=lambda g: g[1] - g[0], reverse=True)
    cuts = sorted(sum(g) // 2 for g in inner[:2])
    if len(cuts) != 2:
        cuts = [width // 3, 2 * width // 3]
    return [0, cuts[0], cuts[1], width]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sheet", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args()
    sheet = remove_watermark(Image.open(args.sheet).convert("RGB"))
    width, height = sheet.size
    bounds = split_columns(sheet)
    OUT.mkdir(parents=True, exist_ok=True)
    meta = {"sheet": args.sheet, "size": [width, height], "bounds": bounds, "cells": []}
    for index in range(3):
        cell = sheet.crop((bounds[index], 0, bounds[index + 1], height))
        matte = matte_white(cell)
        bbox = matte.getchannel("A").getbbox()
        if bbox:
            matte = matte.crop(bbox)
        path = OUT / ("%s-cell%d.png" % (args.name, index + 1))
        matte.save(path)
        meta["cells"].append({"index": index + 1, "file": str(path), "size": list(matte.size)})
        print("cell", index + 1, matte.size, path.name)
    (OUT / ("%s-meta.json" % args.name)).write_text(json.dumps(meta, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()