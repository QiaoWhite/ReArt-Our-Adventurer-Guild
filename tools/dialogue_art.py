"""Build Alissa's three poses and four speech frames per pose."""
from pathlib import Path
import hashlib,json,struct,zlib
from PIL import Image,ImageDraw,ImageChops
import UnityPy
from UnityPy.helpers.MeshHelper import MeshHandler
from UnityPy.export.Texture2DConverter import image_to_texture2d
root=Path(__file__).resolve().parents[1]
pkg=root/'tools/payload'
manifest=json.loads((pkg/'manifest.json').read_text())
data=root.parent/'Our Adventuring Guild_Data'
file=data/'resources.assets'
env=UnityPy.load(str(file))
atlas=next(o.read() for o in env.objects if o.type.name=='SpriteAtlas' and o.peek_name()=='AlissaSpriteAtlas')
pages={}
sheet=Image.open(root/'Alissa-poses.png').convert('RGB')
scale=sheet.width/1000
red,green,blue=sheet.split()
alpha=ImageChops.subtract(ImageChops.darker(red,blue),green).point(lambda v:max(0,min(255,(105-v)*4)))
sheet.putalpha(alpha)
def patch(name,file,offset,old,new,key):
    assert len(new)==len(old) and new!=old and not any(e[6]==key for e in manifest)
    delta=(int.from_bytes(old,'little') ^ int.from_bytes(new,'little')).to_bytes(len(old),'little')
    (pkg/'patches'/key).write_bytes(zlib.compress(delta,3))
    manifest.append([name,file,offset,len(old),hashlib.sha256(old).hexdigest(),hashlib.sha256(new).hexdigest(),key])
for o in env.objects:
    if o.type.name!='Sprite' or not (o.peek_name() or '').startswith('Alissa_'):continue
    s=o.read();kind=s.m_Name.split('_')[1][:-2];frame=int(s.m_Name[-2:])
    i=['Normal','Sad','Crying'].index(kind)
    art=sheet.copy()
    if frame>1:
        x,y=[(184,161),(506,180),(850,181)][i]
        sx,sy=round(x*scale),round(y*scale)
        w=round([0,2.8,4.4,6][frame-1]*scale);h=round([0,1.3,2.5,3.8][frame-1]*scale)
        draw=ImageDraw.Draw(art)
        draw.ellipse((sx-w,sy-h,sx+w,sy+h),fill='#79434b',outline='#72414a')
        if frame>=3:draw.ellipse((sx-w//2,sy,sx+w//2,sy+h-1),fill='#d88684')
    left,right=[(0,341),(342,672),(673,999)][i]
    art=art.crop((round(left*scale),0,round(right*scale),round(528*scale)))
    art=art.crop(art.getbbox())
    rd=dict(atlas.m_RenderDataMap)[s.m_RenderDataKey]
    assert rd.settingsRaw==67 and not s.m_Bones
    tex=rd.texture.deref_parse_as_object()
    page=pages.setdefault(tex.m_Name,(tex,None))
    if page[1] is None:pages[tex.m_Name]=(tex,tex.image.convert('RGBA'))
    page=pages[tex.m_Name][1]
    rect=rd.textureRect;w,h=round(rect.width),round(rect.height)
    art=art.resize((w,h),Image.Resampling.LANCZOS)
    page.paste(art,(round(rect.x),page.height-round(rect.y)-h))
    # The old tight silhouette would cut through the new hair and sleeves.
    # Preserve object size, pivot, key and triangle count, with two live triangles.
    mesh=MeshHandler(s.m_RD,o.version);mesh.process()
    v=mesh.m_Vertices
    xmin=min(p[0] for p in v);xmax=max(p[0] for p in v)
    ymin=min(p[1] for p in v);ymax=max(p[1] for p in v)
    old=o.get_raw_data();vd=s.m_RD.m_VertexData.m_DataSize;idx=bytes(s.m_RD.m_IndexBuffer)
    assert old.count(vd)==old.count(idx)==1
    quad=b''.join(struct.pack('<fff',x,y,0) for x,y in [(xmin,ymin),(xmin,ymax),(xmax,ymax),(xmax,ymin)])
    new=old.replace(vd,quad+vd[len(quad):]).replace(idx,struct.pack('<6H',0,1,2,0,2,3)+bytes(len(idx)-12))
    patch(s.m_Name,file.name,o.byte_start,old,new,'dialogue-'+str(o.path_id)+'.z')
for tex,page in pages.values():
    stream=tex.m_StreamData;raw=b''
    for level in range(tex.m_MipCount):
        encoded,fmt=image_to_texture2d(page,tex.m_TextureFormat);assert fmt==tex.m_TextureFormat
        raw+=encoded
        page=page.resize(tuple(max(1,x//2) for x in page.size),Image.Resampling.LANCZOS)
    with (data/stream.path).open('rb') as fp:fp.seek(stream.offset);old=fp.read(stream.size)
    patch(tex.m_Name,stream.path,stream.offset,old,raw,'atlas-'+str(tex.object_reader.path_id)+'.z')
(pkg/'manifest.json').write_text(json.dumps(manifest))
print(len(manifest),'patch regions')
