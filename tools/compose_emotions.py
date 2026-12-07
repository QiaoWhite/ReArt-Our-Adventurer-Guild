"""Composite face-edited emotion variants onto the base portrait's alpha."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

BASE_DIR = Path("F:/dsh-tmp/guildwork/emotions-fiola")
GEN = Path("F:/dsh-tmp/guildwork/generated/Fiola")
SRC_BASE = Path("F:/dsh-tmp/doubao/npc/Fiola__Normal.png")


def matte_white(image, threshold=246, feather=30):
    from collections import deque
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
    saturation = rgb.max(axis=2) - rgb.min(axis=2)
    luminance = rgb.mean(axis=2)
    shadow = (saturation < 22) & (luminance > 150) & (np.arange(height)[:, None] > height * 0.93)
    alpha = np.where(shadow & (alpha < 0.9), 0.0, alpha)
    return alpha


def main():
    base = Image.open(SRC_BASE).convert("RGB")
    alpha = matte_white(base)
    alpha_image = Image.fromarray((np.clip(alpha, 0, 1) * 255).astype(np.uint8))
    box = alpha_image.getbbox()
    print("base", base.size, "bbox", box)
    GEN.mkdir(parents=True, exist_ok=True)
    for path in sorted(BASE_DIR.glob("*-00-emotion.png")):
        emotion = path.name.split("-00-emotion")[0]
        image = Image.open(path).convert("RGB")
        # decontaminate white spill using the shared alpha
        rgb = np.asarray(image, dtype=np.float32)
        a = alpha[:, :, None]
        safe = np.maximum(a, 0.06)
        fg = (rgb - (1.0 - a) * 255.0) / safe
        rgba = np.dstack([np.clip(fg, 0, 255), np.clip(alpha * 255, 0, 255)]).astype(np.uint8)
        out = Image.fromarray(rgba, "RGBA")
        out = out.crop(box)
        target = GEN / ("%s-00-doubao.png" % emotion)
        out.save(target)
        print("write", target.name, out.size)
    print("done")


if __name__ == "__main__":
    main()
