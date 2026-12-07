"""Make a per-controller checklist from actual bindings and installed art records."""
import collections,csv,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
tables=ROOT/'Handoff';payload=ROOT/'tools/payload'
def read(name):
    with (tables/name).open(encoding='utf-8-sig') as stream:return list(csv.DictReader(stream))
bindings=read('combat-animation-bindings.csv')
renderers=collections.defaultdict(list)
for row in read('combat-renderers.csv'):
    renderers[row['bundle'],row['controller'],row['clip']].append(row)
updates=collections.defaultdict(set)
for f in ('bundle.json','bundle-combat.json','bundle-wolf.json','bundle-wolf-rig.json'):
    spec=json.loads((payload/f).read_text())
    updates[Path(spec['file']).name].update(row[0] for row in spec['assets'])
with (tables/'combat-coverage.csv').open('w',newline='',encoding='utf-8-sig') as dst:
    writer=csv.writer(dst)
    writer.writerow(('bundle','controller_id','controller','clip_id','clip','prefabs','renderer_rows','texture_names','candidate_installed_textures','evidence','in_game'))
    for b in bindings:
        rows=renderers[b['bundle'],b['controller'],b['clip']]
        textures={r['texture'] for r in rows if r['texture']}
        hits=textures&updates[b['bundle']]
        writer.writerow([b['bundle'],b['controller_id'],b['controller'],b['clip_id'],b['clip'],'|'.join(sorted({r['prefab_object'] for r in rows})),len(rows),'|'.join(sorted(textures)),'|'.join(sorted(hits)),'binding + prefab candidates' if rows else 'controller link only','pending'])
