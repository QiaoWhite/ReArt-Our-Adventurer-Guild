"""Remove the Doubao watermark baked into the Misasa source art."""
from pathlib import Path

import numpy as np
from PIL import Image

SRC = Path('F:/Program Files/Steam/steamapps/common/Our Adventurer Guild/GuildRepaint/ArtSources/NPC/Misasa/Normal-00-doubao.png')
OUT = Path('F:/dsh-tmp/misasa-watermark')
OUT.mkdir(parents=True, exist_ok=True)

image = Image.open(SRC).convert('RGBA')
arr = np.array(image)
height, width = arr.shape[:2]
# Watermark sits in the bottom-right corner over a boot; inspect the region.
x0, y0 = int(width * 0.80), int(height * 0.86)
region = arr[y0:, x0:].copy()
r = region[:, :, 0].astype(int)
g = region[:, :, 1].astype(int)
b = region[:, :, 2].astype(int)
a = region[:, :, 3].astype(int)
grey = (np.abs(r - g) < 26) & (np.abs(g - b) < 26) & (r > 140) & (r < 235) & (a > 100)
print('watermark pixels candidate', int(grey.sum()))
# Also treat the pale anti-aliased halo near white as part of the mark when adjacent.
from scipy import ndimage
grown = ndimage.binary_dilation(grey, iterations=2) & (a > 0)
# Fill masked pixels with the nearest non-masked pixel in the same row (left/right),
# falling back to the row above.
filled = region.copy()
mask = grown
for yy in range(mask.shape[0]):
    row = mask[yy]
    if not row.any():
        continue
    xs = np.where(row)[0]
    for xx in xs:
        candidates = []
        for step in range(1, 240):
            for direction in (-1, 1):
                xc = xx + direction * step
                if 0 <= xc < mask.shape[1] and not mask[yy, xc]:
                    candidates.append(region[yy, xc]); break
            else:
                continue
            break
        if candidates:
            filled[yy, xx] = candidates[0]
        elif yy > 0:
            filled[yy, xx] = filled[yy - 1, xx]
arr[y0:, x0:] = filled
cleaned = Image.fromarray(arr)
cleaned.save(OUT / 'Misasa-Normal-cleaned.png')
# Preview against dark background.
thumb = cleaned.copy(); thumb.thumbnail((400, 900), Image.Resampling.LANCZOS)
board = Image.new('RGB', (820, 920), '#24232c')
board.paste(thumb, (10, 10), thumb)
raw = image.copy(); raw.thumbnail((400, 900), Image.Resampling.LANCZOS)
board.paste(raw, (410, 10), raw)
board.save(OUT / 'preview.jpg', quality=92)
print('saved', cleaned.size)
