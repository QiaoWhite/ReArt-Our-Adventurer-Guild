from PIL import Image,ImageDraw
from pathlib import Path
import math, json,zlib,hashlib,UnityPy,shutil
from UnityPy.export.Texture2DConverter import image_to_texture2d
r=Path(__file__).resolve().parents[1]
payload=r/'tools'/'payload'
(payload/'patches').mkdir(exist_ok=True,parents=True)
m=json.loads((r/'manifest.json').read_text())
for e in m: shutil.copy2(r/'patches'/e[-1],payload/'patches'/e[-1])
data=r.parent/'Our Adventuring Guild_Data'
shutil.copy2(data/'CustomPortraits/Female/GuildRepaint_Aster.png',payload/'portrait.png')
def varnish(im,selected,frame):
    w,h=im.size
    pic=Image.new('RGB',im.size);d=ImageDraw.Draw(pic)
    for y in range(h):
        v=y/h
        if frame:
            band=(math.cos(v*math.pi*6)+1)/2
            color=(int(127+99*band),int(83+119*band),int(61+91*band))
        else:
            color=(int(30+24*(1-v)),int((75 if selected else 43)+32*(1-v)),int((92 if selected else 71)+34*(1-v)))
        d.line((0,y,w,y),fill=color)
    for x in [int(.18*w),int(.82*w)]:
        sign=1 if x<w/2 else -1
        for s in [-1,1]:
            points=[(x+sign*i,h//2+s*j) for i,j in [(0,5),(10,12),(19,9),(16,4),(14,9),(10,9)]]
            d.line(points,fill='#c9a975',width=2)
        d.polygon([(x-4,h//2),(x,h//2-7),(x+4,h//2),(x,h//2+7)],fill='#ffdd9e')
    pic.putalpha(im.getchannel('A'))
    return pic
legacy={}
env=UnityPy.load(str(data/'sharedassets3.assets'))
for o in env.objects:
    n=o.peek_name() if o.type.name=='Texture2D' else ''
    if n not in ('GeneralButtonV4Inner','GeneralButtonV4InnerSelected','GeneralButtonV4Frame'):continue
    t=o.read();e=next(e for e in m if e[0]==n and e[1]=='sharedassets3.assets.resS')
    with (data/e[1]).open('rb') as src:src.seek(e[2]);buf=src.read(e[3])
    assert hashlib.sha256(buf).hexdigest()==e[5]
    art=varnish(t.image.convert('RGBA'),'Selected' in n,'Frame' in n)
    art.save(r/'tools'/(n+'.png'))
    chunks=[]
    for level in range(t.m_MipCount):
        chunks.append(image_to_texture2d(art,t.m_TextureFormat)[0])
        art=art.resize(tuple(max(1,x//2) for x in art.size),Image.Resampling.LANCZOS)
    new=b''.join(chunks);assert len(new)==len(buf)
    prev=zlib.decompress((r/'patches'/e[6]).read_bytes())
    original=(int.from_bytes(buf,'little')^int.from_bytes(prev,'little')).to_bytes(len(buf),'little')
    assert hashlib.sha256(original).hexdigest()==e[4]
    legacy[e[6]]=e[5];shutil.copy2(r/'patches'/e[6],payload/'patches'/('legacy-'+e[6]))
    e[5]=hashlib.sha256(new).hexdigest()
    (payload/'patches'/e[6]).write_bytes(zlib.compress((int.from_bytes(original,'little')^int.from_bytes(new,'little')).to_bytes(len(buf),'little')))
(payload/'manifest.json').write_text(json.dumps(m))
(payload/'legacy.json').write_text(json.dumps(legacy))
