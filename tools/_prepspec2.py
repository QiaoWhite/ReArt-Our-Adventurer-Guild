import json
from pathlib import Path
p = Path('F:/dsh-tmp/guildwork/spec/characters.json')
spec = json.loads(p.read_text())
updates = {
 'Selene': {
   'framing': 'cowboy shot, standing, facing viewer',
   'prompt': '1girl, long pink hair, twin braids, white fox ear hood, dark grey long coat, gold trim, eyes closed',
   'emotions': {'Normal': 'neutral expression, eyes closed, calm',
                'Angry': 'annoyed expression, angry, glaring',
                'Smiling': 'smiling, eyes closed, happy'}
 },
 'Witch': {
   'framing': 'full body, standing, facing viewer',
   'prompt': '1girl, very long black hair covering face, red lips, horned white bone mask, dark purple robe, fur trim',
   'emotions': {'Normal': 'neutral expression, calm', 'Custom': 'smirk, mysterious'}
 },
 'WitchAlternate': {
   'framing': 'full body, standing, facing viewer',
   'prompt': '1girl, very long black hair covering face, red lips, pale skin, dark purple robe, fur trim, gold sash, dagger',
   'emotions': {'Normal': 'neutral expression, calm', 'Serious': 'serious expression',
                'Angry': 'angry expression', 'Sad': 'sad expression',
                'Crying': 'crying, tears', 'Custom': 'smirk, hand on hip'}
 },
 'Shen': {
   'framing': 'cowboy shot, standing, facing viewer',
   'prompt': '1boy, long black hair, high ponytail, white haori, black trim, white kitsune mask, red markings, green gem earring',
   'emotions': {'Normal': 'neutral expression, calm', 'Smiling': 'gentle smile'}
 },
 'Yu': {
   'framing': 'cowboy shot, standing, facing viewer',
   'prompt': '1boy, long black hair, high ponytail, white haori, black trim, blue sash, gentle',
   'emotions': {'Normal': 'neutral expression, calm', 'Custom': 'warm smile, eyes closed'}
 },
 'Misasa': {
   'framing': 'full body, standing, facing viewer',
   'prompt': '1girl, tan skin, purple spiky ponytail, green tribal outfit, fur trim, leather bracers',
   'emotions': {'Normal': 'neutral confident expression'}
 }
}
for name, data in updates.items():
    spec['characters'].setdefault(name, {}).update(data)
p.write_text(json.dumps(spec, indent=1, ensure_ascii=False))
# tile sizes from character.json exports
tiles = {}
for name in updates:
    meta = json.loads((Path('F:/dsh-tmp/guildwork/assets/characters') / name / 'character.json').read_text())
    tiles[name] = [meta['size_range']['width'][1], meta['size_range']['height'][1]]
# second batch config (attempts 1)
cfg = {'characters': list(updates), 'attempts': 1, 'steps': 20, 'guidance': 7.0, 'tile_sizes': tiles}
Path('F:/dsh-tmp/guildwork/spec/gen_jobs2.json').write_text(json.dumps(cfg, indent=1))
print(cfg)
