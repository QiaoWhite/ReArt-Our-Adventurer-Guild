"""Prepare main-menu key art + transparent layer textures and build the top-level batch spec."""
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SRC = Path('F:/dsh-tmp/doubao/t2i/MainMenu__keyart2.png')
OUT = Path('F:/dsh-tmp/menu-art')
OUT.mkdir(parents=True, exist_ok=True)

TARGET = (2048, 1152)


def remove_watermark(image):
    arr = np.array(image.convert('RGB'), dtype=np.uint8)
    height, width = arr.shape[:2]
    x0, y0 = int(width * 0.86), int(height * 0.93)
    region = arr[y0:, x0:]
    r = region[:, :, 0].astype(int)
    g = region[:, :, 1].astype(int)
    b = region[:, :, 2].astype(int)
    grey = (abs(r - g) < 55) & (abs(g - b) < 55) & (r > 120) & (r < 245)
    if grey.any():
        rows = np.where(grey.any(axis=1))[0]
        cols = np.where(grey.any(axis=0))[0]
        if len(rows) and len(cols):
            top = y0 + rows.min() - 6
            bottom = y0 + rows.max() + 7
            left = x0 + cols.min() - 8
            right = x0 + cols.max() + 9
            height_patch = bottom - top
            width_patch = right - left
            # Fill the watermark with grass sampled just above it (same scene).
            source_top = max(0, top - height_patch - 12)
            donor = arr[source_top:source_top + height_patch, left:right].copy()
            region = arr[top:bottom, left:right]
            arr[top:bottom, left:right] = donor
            # Feather the seam.
            feathered = Image.fromarray(arr[top:bottom, left:right]).filter(ImageFilter.GaussianBlur(2.0))
            seam = 4
            arr[top:top + seam, left:right] = np.array(feathered)[:seam]
            arr[bottom - seam:bottom, left:right] = np.array(feathered)[-seam:]
    return Image.fromarray(arr)


art = remove_watermark(Image.open(SRC).convert('RGB'))
# Cover-crop to 16:9 then resize to the texture size.
art_ratio = art.width / art.height
target_ratio = TARGET[0] / TARGET[1]
if art_ratio > target_ratio:
    new_w = round(art.height * target_ratio)
    left = (art.width - new_w) // 2
    art = art.crop((left, 0, left + new_w, art.height))
else:
    new_h = round(art.width / target_ratio)
    top = (art.height - new_h) // 2
    art = art.crop((0, top, art.width, top + new_h))
art = art.resize(TARGET, Image.Resampling.LANCZOS)

# Slight left-side darkening so the menu text panel stays readable.
shade = Image.new('L', TARGET, 0)
draw = ImageDraw.Draw(shade)
span = int(TARGET[0] * 0.46)
for x in range(span):
    value = int(150 * (1.0 - (x / span) ** 0.85))
    draw.line([(x, 0), (x, TARGET[1])], fill=value)
shade = shade.filter(ImageFilter.GaussianBlur(18))
black = Image.new('RGB', TARGET, (6, 8, 18))
art = Image.composite(black, art, shade.point(lambda v: v // 2)).convert('RGB') if False else art
overlay = Image.composite(black, art, shade)
art = Image.blend(art, overlay, 0.55)
art.save(OUT / 'menu-v3.png')
art.save(OUT / 'menu-preview.jpg', quality=92)

specs = []
textures = [
    ('MainMenuV3', 634, 'menu-v3.png', TARGET),
    ('MainMenuV3Grass', 421, None, (2048, 1152)),
    ('MainMenuCharacter1V3', 42, None, (1024, 2048)),
    ('MainMenuCharacter2V3', 43, None, (2048, 2048)),
    ('MainMenuCharacter3V3', 45, None, (1024, 2048)),
    ('MainMenuCharacter4V3', 46, None, (2048, 2048)),
]
for name, path_id, image, size in textures:
    if image is None:
        image = 'transparent-%dx%d.png' % size
        Image.new('RGBA', size, (0, 0, 0, 0)).save(OUT / image)
    specs.append({'name': name, 'path_id': path_id, 'image': image})
(OUT / 'menu-batch.json').write_text(json.dumps({'textures': specs}, indent=2))
print('art', art.size)
print('batch', json.dumps(specs, indent=0).replace('\n', ' '))