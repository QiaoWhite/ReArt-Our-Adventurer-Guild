import sys, json, time
sys.path.insert(0,'.')
import guild_assets as ga
from pathlib import Path
CLEAN = Path('F:/dsh-tmp/guild-clean/Our Adventuring Guild_Data')
out = {}
# top-level assets
for path in sorted(CLEAN.glob('*.assets')):
    try:
        env = ga.UnityPy.load(str(path)) if False else __import__('UnityPy').load(str(path))
    except Exception as e:
        print('skip', path.name, e); continue
    infos = ga.atlas_info(env)
    for name, info in infos.items():
        out.setdefault(name, []).append({'container': path.name, 'kind':'assets',
            'sprites':len(info['sprites']),
            'pages':{p: (t.m_Width,t.m_Height) for p,t in info['pages'].items()}})
    if infos: print(path.name, '->', len(infos), 'atlases;', sum(len(i['sprites']) for i in infos.values()), 'sprites', flush=True)
# main bundle
a = ga.Archive(ga.main_bundle(CLEAN))
infos = ga.atlas_info(a.env())
for name, info in infos.items():
    out.setdefault(name, []).append({'container': 'main-bundle', 'kind':'bundle',
        'sprites':len(info['sprites']),
        'pages':{p: (t.m_Width,t.m_Height) for p,t in info['pages'].items()}})
print('main bundle ->', len(infos), 'atlases')
# dlc bundle
try:
    d = ga.Archive(ga.dlc_bundle(CLEAN))
    dinfos = ga.atlas_info(d.env())
    for name, info in dinfos.items():
        out.setdefault(name, []).append({'container': 'dlc-bundle', 'kind':'bundle',
            'sprites':len(info['sprites']),
            'pages':{p: (t.m_Width,t.m_Height) for p,t in info['pages'].items()}})
    print('dlc bundle ->', len(dinfos), 'atlases')
except Exception as e:
    print('dlc error', e)
Path('/f/dsh-tmp/guildwork').mkdir(parents=True, exist_ok=True)
Path('/f/dsh-tmp/guildwork/atlas-inventory.json').write_text(json.dumps(out, indent=1))
print('TOTAL ATLAS NAMES', len(out))
for name in sorted(out):
    infos = out[name]
    print(name, [(i['container'], i['sprites'], len(i['pages'])) for i in infos])
