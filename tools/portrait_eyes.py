"""Redraw iris detail inside the game's twelve tintable eye sprite pairs."""
from pathlib import Path
import hashlib, json, zlib
import numpy as np
from PIL import Image, ImageDraw
import UnityPy
from UnityPy.export.Texture2DConverter import image_to_texture2d

root=Path(__file__).resolve().parents[1]
pkg=root/'tools/payload'
data=root.parent/'Our Adventuring Guild_Data'
env=UnityPy.load(str(data/'sharedassets2.assets'))
atlas=next(o.read() for o in env.objects if o.type.name=='SpriteAtlas' and o.peek_name()=='EyesSpriteAtlas')
render=dict(atlas.m_RenderDataMap)
pages={}
examples=[]
for ptr in atlas.m_PackedSprites:
    sprite=ptr.deref_parse_as_object()
    if not sprite.m_Name.startswith('Eyes_') or not sprite.m_Name.endswith(('_Base','_Eyes')):continue
    rd=render[sprite.m_RenderDataKey]
    assert rd.settingsRaw==67
    tex=rd.texture.deref_parse_as_object()
    if tex.m_Name not in pages:pages[tex.m_Name]=(tex,tex.image.convert('RGBA'))
    page=pages[tex.m_Name][1]
    rect=rd.textureRect
    pos=(round(rect.x),page.height-round(rect.y+rect.height))
    src=sprite.image.convert('RGBA')
    arr=np.array(src)
    h,w=arr.shape[:2]
    lum=arr[:,:,0]
    alpha=arr[:,:,3]
    yy,xx=np.indices((h,w))
    dest=arr.copy()
    for half in [xx<w//2,xx>=w//2]:
        mask=(alpha>150)&(lum>65)&half
        gy,gx=np.where(mask)
        if len(gx)<8:raise ValueError(sprite.m_Name)
        x0,x1=np.quantile(gx,[.015,.985]);y0,y1=np.quantile(gy,[.015,.985])
        u=(xx-x0)/max(1,x1-x0);v=(yy-y0)/max(1,y1-y0)
        pupil=((u-.5)/.23)**2+((v-.44)/.34)**2<1
        shine=((u-.29)/.14)**2+((v-.23)/.105)**2<1
        fleck=((u-.72)/.085)**2+((v-.68)/.06)**2<1
        value=np.select([shine|fleck,pupil,v<.25,v<.5,v<.73],[253,34,78,115,163],default=204)
        rays=(np.cos(np.arctan2(v-.46,u-.5)*13)>.86)&(v>.6)
        value=np.where(rays,np.minimum(value+22,255),value)
        for c in range(3):dest[:,:,c][mask]=value[mask]
    im=Image.fromarray(dest)
    changed=np.any(dest!=arr,axis=2)
    page.paste(im,pos,Image.fromarray((changed*255).astype('uint8')))
    examples.append((sprite.m_Name,src,im))
rows=json.loads((pkg/'manifest.json').read_text())
for tex,page in pages.values():
    stream=tex.m_StreamData
    with (data/stream.path).open('rb') as fp:fp.seek(stream.offset);raw=fp.read(stream.size)
    key=f'eye-{tex.object_reader.path_id}.z'
    assert not any(r[1:3]==[stream.path,stream.offset] for r in rows)
    parts=[]
    for i in range(tex.m_MipCount):
        block,fmt=image_to_texture2d(page,tex.m_TextureFormat);assert fmt==tex.m_TextureFormat
        parts.append(block);page=page.resize(tuple(max(1,n//2) for n in page.size),Image.Resampling.LANCZOS)
    new=b''.join(parts);assert len(new)==len(raw)
    delta=bytes(a^b for a,b in zip(new,raw))
    (pkg/'patches'/key).write_bytes(zlib.compress(delta,6))
    rows.append([tex.m_Name,stream.path,stream.offset,len(raw),hashlib.sha256(raw).hexdigest(),hashlib.sha256(new).hexdigest(),key])
(pkg/'manifest.json').write_text(json.dumps(rows))
out=Image.new('RGB',(690,((len(examples)+1)//2)*106),'#dbbdac')
d=ImageDraw.Draw(out)
for i,(name,src,im) in enumerate(sorted(examples,key=lambda x:x[0])):
    x=(i%2)*345;y=(i//2)*106
    out.paste(src,(x,y),src);out.paste(im,(x+170,y),im)
    d.text((x+6,y+83),name.replace('Portrait_',''),fill='#3a2c38')
out.save(root/'Release/Portrait-Eyes.jpg',quality=94)
print(len(examples),'eye styles',len(pages),'pages')
