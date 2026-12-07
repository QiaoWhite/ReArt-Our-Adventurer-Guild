import sys, json
sys.path.insert(0, '.')
import guild_assets as ga
from pathlib import Path
CLEAN = 'F:/dsh-tmp/guild-clean/Our Adventuring Guild_Data'
a = ga.Archive(ga.main_bundle(CLEAN))
env = a.env()
print('env objects', len(env.objects))
# count SpriteRenderers and their external sprite refs
go_names = {}
for o in env.objects:
    if o.type.name == 'GameObject' and (o.peek_name() or '').find('MainMenu') >= 0:
        go_names[o.path_id] = o.peek_name()
print('gameobjects with MainMenu in bundle', len(go_names), list(go_names.items())[:10])
# sprites in bundle whose name starts with Layer
layer_sprites = [o.peek_name() for o in env.objects if o.type.name == 'Sprite' and (o.peek_name() or '').startswith('Layer')]
print('layer sprites', len(layer_sprites))
# sprite renderers total
count = 0
for o in env.objects:
    if o.type.name == 'SpriteRenderer':
        count += 1
print('sprite renderers', count)
Path('F:/dsh-tmp/bundle-probe.txt').write_text(json.dumps({'go': go_names, 'layers': layer_sprites[:40], 'renderers': count}))
