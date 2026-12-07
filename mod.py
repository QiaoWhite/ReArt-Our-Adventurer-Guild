from pathlib import Path

import sys, json, hashlib, zlib, re
import UnityPy
from UnityPy.export.Texture2DConverter import image_to_texture2d
from PIL import Image, ImageOps, ImageEnhance
root=Path(__file__).resolve().parent
data=root.parent/'Our Adventuring Guild_Data'
def digest(b): return hashlib.sha256(b).hexdigest()
def build():
    entries=[]
    for file in sorted(data.glob('*.assets')):
        env=UnityPy.load(str(file))
        for obj in env.objects:
            if obj.type.name!='Texture2D': continue
            name=obj.peek_name() or ''
            original_art=name in ('Blacksmith','BlacksmithInterior','TavernBackground','TavernBackgroundNight','AlissaPortrait')
            ui=re.search('Button|GeneralUI_SpriteAtlas|Blacksmith(Crafting|Enhance)Symbol|FrameV[0-9]',name,re.I)
            scene=re.search('TavernBackground|DormitoryBackground|TrainingsgroundBackground|DungeonAtlas|OldRuinsFloor',name,re.I)
            char=re.search('(Face|Hair|Outfit|Armor|CharacterBase).*SpriteAtlas',name,re.I)
            if not (original_art or ui or scene or char): continue
            tex=obj.read()
            stream=tex.m_StreamData
            if not stream or not stream.path or tex.m_TextureFormat not in (3,4,10,12): continue
            im=tex.image.convert('RGBA')
            if original_art:
                art=Image.open(root/(name+'.png')).convert('RGBA')
                if name=='Blacksmith':
                    box=im.getchannel('A').getbbox()
                    cut=art.crop(art.getchannel('A').getbbox()).resize((box[2]-box[0],box[3]-box[1]),Image.Resampling.LANCZOS)
                    im=Image.new('RGBA',im.size);im.paste(cut,box[:2])
                else: im=ImageOps.fit(art,im.size,method=Image.Resampling.LANCZOS)
            else:
                rgb=im.convert('RGB')
                if ui:
                    tone=ImageOps.colorize(ImageOps.grayscale(rgb),'#19223e','#ffdfa0',mid='#52648a')
                    styled=Image.blend(rgb,tone,0.65)
                else:
                    styled=ImageEnhance.Color(rgb).enhance(1.2)
                    stepped=styled.point(lambda x: min(255,round(x/16)*16))
                    styled=Image.blend(styled,stepped,0.6)
                styled.putalpha(im.getchannel('A'));im=styled
            parts=[]
            for level in range(max(1,tex.m_MipCount)):
                b,fmt=image_to_texture2d(im,tex.m_TextureFormat)
                if fmt!=tex.m_TextureFormat: raise ValueError(name)
                parts.append(b)
                if level+1<tex.m_MipCount: im=im.resize(tuple(max(1,x//2) for x in im.size),Image.Resampling.LANCZOS)
            new=b''.join(parts)
            if len(new)!=stream.size: continue
            path=data/Path(stream.path).name
            with path.open('rb') as f:
                f.seek(stream.offset);old=f.read(stream.size)
            if old==new:continue
            patch=zlib.compress(bytes(a^b for a,b in zip(old,new)),1)
            key=file.stem+'-'+str(obj.path_id)+'.z'
            (root/'patches'/key).write_bytes(patch)
            entries.append([name,path.name,stream.offset,stream.size,digest(old),digest(new),key])
    (root/'manifest.json').write_text(json.dumps(entries,indent=1))
def apply(undo):
    entries=json.loads((root/'manifest.json').read_text())
    for write in (False,True):
        for name,file,offset,size,old,new,key in entries:
            with (data/file).open('r+b' if write else 'rb') as f:
                f.seek(offset);buf=f.read(size)
                src,dst=(new,old) if undo else (old,new)
                if digest(buf)==dst:continue
                if digest(buf)!=src:raise RuntimeError('Game version or mod conflict: '+name)
                delta=zlib.decompress((root/'patches'/key).read_bytes())
                result=(int.from_bytes(buf,'little') ^ int.from_bytes(delta,'little')).to_bytes(size,'little')
                if digest(result)!=dst:raise RuntimeError('Patch damaged: '+key)
                if write:f.seek(offset);f.write(result)
    portrait=data/'CustomPortraits/Female/GuildRepaint_Aster.png'
    import io
    output=io.BytesIO()
    hero=Image.open(root/'Heroine.png').convert('RGBA')
    hero.thumbnail((900,930),Image.Resampling.LANCZOS)
    canvas=Image.new('RGBA',(1024,1024));canvas.paste(hero,((1024-hero.width)//2,1024-hero.height));canvas.save(output,format='PNG')
    if portrait.exists() and portrait.read_bytes()!=output.getvalue():raise RuntimeError('Portrait conflict')
    if undo:portrait.unlink(missing_ok=True)
    else:portrait.write_bytes(output.getvalue())
    print(len(entries),'textures', 'restored' if undo else 'installed')
if __name__=='__main__':
    if sys.argv[1]=='build':
        (root/'patches').mkdir(exist_ok=True);build()
    elif sys.argv[1] in ('install','restore'):apply(sys.argv[1]=='restore')

