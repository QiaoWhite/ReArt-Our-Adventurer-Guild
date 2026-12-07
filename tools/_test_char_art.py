"""Round-trip test for char_art stage building on a scratch bundle."""
import sys, json, hashlib, time
from pathlib import Path
sys.path.insert(0, '.')
from PIL import Image, ImageDraw
import char_art
import guild_assets as ga
from bundle_install import rebuild_bundle

def log(*args):
    print(round(time.time() - T0, 1), *args, flush=True)

T0 = time.time()
CLEAN = Path('F:/dsh-tmp/guild-clean/Our Adventuring Guild_Data')
bundle = ga.main_bundle(CLEAN)
out = Path('F:/dsh-tmp/buildtest/stages')
out.mkdir(parents=True, exist_ok=True)
patches = out / 'patches'
patches.mkdir(exist_ok=True)
stage_path = out / 'test-char.json'

log('bundle', bundle.name, bundle.stat().st_size)
info = ga.atlas_info(ga.Archive(bundle).env(), {'Fiola_SpriteAtlas'})['Fiola_SpriteAtlas']
log('atlas info loaded')
entry = next(s for s in info['sprites'] if s['name'] == 'Fiola_Normal02')
w, h = entry['rect'][2], entry['rect'][3]
art = Image.new('RGBA', (w, h), (230, 60, 200, 255))
d = ImageDraw.Draw(art)
d.rectangle((0, 0, w // 3, h // 3), fill=(120, 200, 255, 255))
d.text((10, 10), 'TEST', fill=(255, 255, 255, 255))
log('tile', w, h)
spec = char_art.build_bundle_stage(bundle, {'Fiola_Normal02': art}, stage_path, 'testchar-block-', {'Fiola_SpriteAtlas'}, patches_dir=patches)
log('stage built regions', len(spec['regions']), 'assets', len(spec['assets']), 'old', spec['old'])
log('patches written')
work = Path('F:/dsh-tmp/buildtest/bundles')
work.mkdir(parents=True, exist_ok=True)
forward = work / 'forward.bundle'
back = work / 'back.bundle'
if forward.exists(): forward.unlink()
if back.exists(): back.unlink()
rebuild_bundle(bundle, forward, spec, patches, False)
h1 = hashlib.sha256(forward.read_bytes()).hexdigest()
log('forward built', h1[:16])
spec['new'] = h1
rebuild_bundle(forward, back, spec, patches, True)
h2 = hashlib.sha256(back.read_bytes()).hexdigest()
log('reverse built', h2[:16], 'match', h2 == spec['old'])
arc = ga.Archive(forward)
infos = ga.atlas_info(arc.env(), {'Fiola_SpriteAtlas'})
e = next(s for s in infos['Fiola_SpriteAtlas']['sprites'] if s['name'] == 'Fiola_Normal02')
img, rec = ga.read_texture(arc, infos['Fiola_SpriteAtlas']['pages'][e['page']])
tile = ga.sprite_rect_crop(img, e)
tile.save('F:/dsh-tmp/buildtest/readback.png')
log('readback', tile.size, tile.getpixel((tile.width // 2, tile.height // 2)))