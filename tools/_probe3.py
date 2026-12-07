import sys, time, json
sys.path.insert(0,'.')
import guild_assets as ga
from PIL import Image
a = ga.Archive(ga.main_bundle())
infos = ga.atlas_info(a.env())
out={}
for name,i in sorted(infos.items()):
    sp=i['sprites']
    sizes=[(s['rect'][2],s['rect'][3]) for s in sp]
    settings=set()
    bones=sum(1 for s in sp if s['bones'])
    out[name]={'pages':len(i['pages']),'sprites':len(sp),'sizes':sizes[:6],'bones':bones,
               'first':[s['name'] for s in sp[:8]]}
for k in ['Fiola_SpriteAtlas','Saintess_SpriteAtlas','WitchAlternate_SpriteAtlas','TsukiSpriteAtlas','SeranSpriteAtlas','Selene_SpriteAtlas','Shen_SpriteAtlas','Yu_SpriteAtlas','Misasa_SpriteAtlas','Faces12_SpriteAtlas','Face03_FemaleSpriteAtlas','Hair33_SpriteAtlas','Hair_39_SpriteAtlas','ClassesLowRes_SpriteAtlas','VillageSpriteAtlas','DungeonAtlas','ForestSpriteAtlas','CaveSpriteAtlas','OldRuinsSpriteAtlas','BattleSceneUI','DLC_ClassesSpriteAtlas','ClassesSpriteAtlas']:
    if k in out: print(k, json.dumps(out[k]))
print('ALL ATLASES:', len(out))
print(','.join(sorted(out)))
