"""Use one canonical illustration for every expression group of a character.

Doubao's independent generations drift in body/outfit details, so the first
consistent deliverable uses a single validated base portrait for all emotion
tiles.  Expression variation is a documented TODO (regenerate tomorrow with the
base as an image-to-image reference, quota permitting).
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from collections import deque

BASE = Path("F:/dsh-tmp/doubao/npc/Fiola__Normal.png")
GEN = Path("F:/dsh-tmp/guildwork/generated/Fiola")
EMOTIONS = ["Normal", "Smiling", "Happy", "Sad", "SadSmile", "Serious", "Angry", "Worried", "Custom"]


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
    saturation = rgb.max(axis=2) - rgb.min(axis=2)
    luminance = rgb.mean(axis=2)
    shadow = (saturation < 22) & (luminance > 150) & (np.arange(height)[:, None] > height * 0.93)
    alpha = np.where(shadow & (alpha < 0.9), 0.0, alpha)
    safe = np.maximum(alpha, 0.06)[:, :, None]
    fg = (rgb - (1.0 - alpha[:, :, None]) * 255.0) / safe
    return Image.fromarray(np.dstack([np.clip(fg, 0, 255), np.clip(alpha * 255, 0, 255)]).astype(np.uint8), "RGBA")


def main():
    base = Image.open(BASE).convert("RGB")
    rgba = matte_white(base)
    box = rgba.getchannel("A").getbbox()
    rgba = rgba.crop(box)
    GEN.mkdir(parents=True, exist_ok=True)
    for emotion in EMOTIONS:
        target = GEN / ("%s-00-doubao.png" % emotion)
        rgba.save(target)
        print("write", target.name, rgba.size)


if __name__ == "__main__":
    main()
