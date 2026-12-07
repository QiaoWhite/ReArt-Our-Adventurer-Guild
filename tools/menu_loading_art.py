"""Build the loading/splash background (MainMenuV2) from the new key art."""
import json
from pathlib import Path

from PIL import Image, ImageFilter, ImageDraw

OUT = Path('F:/dsh-tmp/menu-art')
SRC = Image.open(OUT / 'menu-v3.png').convert('RGB')
TARGET = (2048, 1141)
# Cover-crop to the target aspect.
ratio = SRC.width / SRC.height
target_ratio = TARGET[0] / TARGET[1]
if ratio > target_ratio:
    new_w = round(SRC.height * target_ratio)
    left = (SRC.width - new_w) // 2
    art = SRC.crop((left, 0, left + new_w, SRC.height))
else:
    new_h = round(SRC.width / target_ratio)
    top = (SRC.height - new_h) // 2
    art = SRC.crop((0, top, SRC.width, top + new_h))
art = art.resize(TARGET, Image.Resampling.LANCZOS)
# Loading screens often cover the art with UI, add a soft vignette for readability.
shade = Image.new('L', TARGET, 0)
draw = ImageDraw.Draw(shade)
for x in range(TARGET[0]):
    value = int(80 * max(0.0, (x / TARGET[0] - 0.55)) / 0.45)
    draw.line([(x, 0), (x, TARGET[1])], fill=value)
art = Image.composite(Image.new('RGB', TARGET, (4, 6, 14)), art, shade.filter(ImageFilter.GaussianBlur(24)))
art.save(OUT / 'menu-v2.png')
spec = {'textures': [{'name': 'MainMenuV2', 'path_id': 35, 'image': 'menu-v2.png'}]}
(OUT / 'menu-v2-batch.json').write_text(json.dumps(spec, indent=2))
print('menu-v2', art.size)
