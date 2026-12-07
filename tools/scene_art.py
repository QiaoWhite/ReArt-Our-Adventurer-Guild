from pathlib import Path
import hashlib,json,zlib,shutil
import UnityPy
from PIL import Image,ImageOps
from UnityPy.export.Texture2DConverter import image_to_texture2d
r=Path(__file__).resolve().parents[1];p=r/'tools/payload';data=r.parent/'Our Adventuring Guild_Data'
rows=json.loads((p/'manifest.json').read_text());legacy=json.loads((p/'legacy.json').read_text());sheet=Image.open(r/'Guild-scenes.png').convert('RGB')
regions={'DormitoryBackground':(1,1,1418,797),'TrainingsgroundBackground':(1432,1,2847,797),'MainMenuV2':(1,814,1418,1599),'MainMenuV3':(1432,814,2847,1500)}
digest=lambda b:hashlib.sha256(b).hexdigest()
for file in sorted(data.glob('*.assets')):
 for o in UnityPy.load(str(file)).objects:
  if o.type.name!='Texture2D' or o.peek_name() not in regions:continue
  t=o.read();stream=t.m_StreamData;key=file.stem+'-'+str(o.path_id)+'.z';slot=next((e for e in rows if e[6]==key),None)
  with (data/stream.path).open('rb') as f:f.seek(stream.offset);raw=f.read(stream.size)
  if slot and digest(raw)==slot[5]:
   delta=zlib.decompress((p/'patches'/key).read_bytes())
   raw=(int.from_bytes(raw,'little')^int.from_bytes(delta,'little')).to_bytes(len(raw),'little')
  if slot:
   assert digest(raw)==slot[4];legacy[key]=slot[5];shutil.copy(p/'patches'/key,p/'patches'/('legacy-'+key))
  im=ImageOps.fit(sheet.crop(regions[t.m_Name]),(t.m_Width,t.m_Height),method=Image.Resampling.LANCZOS)
  im.save(r/(t.m_Name+'.png'));parts=[]
  for level in range(t.m_MipCount):
   b,fmt=image_to_texture2d(im,t.m_TextureFormat);assert fmt==t.m_TextureFormat;parts.append(b);im=im.resize(tuple(max(1,x//2) for x in im.size),Image.Resampling.LANCZOS)
  new=b''.join(parts);assert len(new)==len(raw)
  (p/'patches'/key).write_bytes(zlib.compress((int.from_bytes(new,'little')^int.from_bytes(raw,'little')).to_bytes(len(raw),'little'),3))
  entry=[t.m_Name,stream.path,stream.offset,len(raw),digest(raw),digest(new),key]
  if slot:slot[:]=entry
  else:rows.append(entry)
(p/'legacy.json').write_text(json.dumps(legacy));(p/'manifest.json').write_text(json.dumps(rows))
