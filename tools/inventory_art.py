"""Draw guild inventory icons and encode them in the original Unity formats."""
import hashlib
import json
import math
import re
import zlib
from pathlib import Path

import UnityPy
from PIL import Image, ImageChops, ImageDraw, ImageOps
from UnityPy.export.Texture2DConverter import image_to_texture2d

PROJECT = Path(__file__).resolve().parents[1]
DATA = PROJECT.parent / 'Our Adventuring Guild_Data'
PAYLOAD = PROJECT / 'tools/payload'
INK = '#202139'
BRASS = '#bf8652'
GOLD = '#f2cea0'
PALE = '#fff3cc'

def polygon(draw, points, fill, outline=INK, width=4):
    draw.polygon(points, fill)
    draw.line([*points, points[0]], fill=outline, width=width, joint='curve')

def gem(draw, x, y, w, h, colors):
    light, mid, dark = colors
    points = [(x,y-h),(x+w,y-h//4),(x+w*2//3,y+h//2),(x,y+h),(x-w*2//3,y+h//2),(x-w,y-h//4)]
    polygon(draw, points, dark)
    draw.polygon([points[0],points[1],(x+2,y+4),points[5]],mid)
    draw.polygon([points[0],(x-2,y-4),points[5]],light)
    draw.line([points[5],points[0],points[1]], fill=PALE,width=2)

STONES = [
    ('#ffb9ab','#e65f70','#862f5b'), ('#adf3ff','#50bbeb','#355288'),
    ('#dfceff','#aa7ce5','#604782'), ('#c8ffe0','#5bc6a0','#286b6d'),
    ('#fff3af','#f1bc62','#ac634c'), ('#ffc9e9','#f087b4','#8e487c')]
GROUPS = [('health|life|vampire|blood|strength|attack|warrior|fire|flaming|bravery',0),
          ('mana|mage|ice|casting|wisdom|intelligen',1),('lightning|teleport|mind|immunity|trait',2),
          ('earth|poison|agility|speed|dodge|wildwood|regener|movement',3),
          ('endurance|defen|protect|accuracy|keen|bless|knight|crit',4),('charisma|love|joy|grace',5)]

def draw_icon(name,kind):
    n=name.lower()
    seed=int.from_bytes(hashlib.sha256(n.encode()).digest()[:4],'big')
    index=next((i for pattern,i in GROUPS if re.search(pattern,n)),seed%6)
    colors=STONES[index]
    pic=Image.new('RGB',(256,256))
    p=pic.load()
    for y in range(256):
        for x in range(256):
            halo=max(0,1-math.hypot((x-106)/176,(y-102)/167))
            p[x,y]=(int(23+37*halo),int(27+33*halo),int(44+35*halo))
    d=ImageDraw.Draw(pic)
    for x,y,s,t in [(8,8,1,1),(247,8,-1,1),(8,247,1,-1),(247,247,-1,-1)]:
        d.line([(x,y+29*t),(x,y+7*t),(x+7*s,y),(x+29*s,y)], fill='#787080',width=2)
        d.polygon([(x+4*s,y+14*t),(x+6*s,y+6*t),(x+14*s,y+4*t),(x+9*s,y+9*t)], fill=BRASS)
    d.ellipse((30,30,226,226),outline='#464354',width=1)
    layer=Image.new('RGBA',pic.size); d=ImageDraw.Draw(layer)
    if kind=='flask':
        wide= 'medium' in n or 'permanent' in n or 'elixir' in n
        w=57 if wide else 39
        pts=[(111,59),(145,59),(145,91),(128+w,117),(134+w,155),(126+w,187),(149,207),(107,207),(130-w,187),(122-w,155),(128-w,117),(111,91)]
        polygon(d,pts,'#a6c9d1')
        inner=[(130-w,129),(119,133),(142,126),(126+w,129),(130+w,154),(122+w,183),(147,202),(109,202),(134-w,183),(126-w,154)]
        polygon(d,inner,colors[1],colors[2],2)
        d.polygon([inner[4],inner[5],inner[6],inner[7],(139,184)],fill=colors[2])
        d.line(inner[:4],fill=colors[0],width=4)
        d.line([(116,73),(116,93),(135-w,118),(131-w,150)],fill='#efffff',width=5)
        polygon(d,[(111,40),(146,40),(142,61),(114,61)],'#b47c58')
        d.line([(115,43),(142,43)],fill=GOLD,width=4)
        polygon(d,[(103,59),(152,59),(150,72),(105,72)],BRASS)
        d.line([(108,62),(148,62)], fill=PALE,width=3)
        d.line([(146,72),(158,91),(157,110)],fill=GOLD,width=3)
        gem(d,157,116,6,9,colors)
        gem(d,126,164,14,19,(PALE,GOLD,BRASS))
        layer=layer.rotate(24,resample=Image.Resampling.BICUBIC)
    elif kind=='ring':
        box=(52,68,201,202)
        d.ellipse(box,fill=INK)
        d.ellipse((56,72,197,198),fill=BRASS)
        d.ellipse((64,78,184,183),fill=GOLD)
        d.ellipse((76,91,174,170),fill=INK)
        d.ellipse((80,96,170,165),fill=(0,0,0,0))
        d.arc((55,69,198,197),38,147,fill=PALE,width=4)
        if n=='oldring':
            d.arc((61,74,191,190),192,264,fill=PALE,width=5)
        else:
            for x,s in [(107,-1),(155,1)]:
                polygon(d,[(x,72),(x+22*s,84),(x+36*s,111),(x+9*s,96)],BRASS)
                d.line([(x,76),(x+20*s,88),(x+29*s,103)],fill=GOLD,width=3)
            gem(d,131,76,33,36,(PALE,GOLD,BRASS))
            gem(d,131,75,24,27,colors)
        layer=layer.rotate(-26,resample=Image.Resampling.BICUBIC)
    else:
        for i in range(13):
            y=23+i*7
            for s in [-1,1]:
                x=128+s*(61-i*4)
                d.ellipse((x-4,y-6,x+4,y+6),outline=GOLD,width=2)
        for k in range(8):
            ang=k*math.pi/4
            def point(radius,turn=0):
                return (128+radius*math.sin(ang+turn),149+radius*math.cos(ang+turn))
            polygon(d,[point(59),point(34,.25),point(22),point(34,-.25)],BRASS)
            d.line([point(56),point(29)],fill=GOLD,width=3)
        gem(d,128,149,31,39,(PALE,GOLD,BRASS))
        gem(d,128,148,23,30,colors)
        gem(d,128,210,6,11,colors)
    pic.paste(layer,mask=layer.getchannel('A'))
    d=ImageDraw.Draw(pic)
    # Engraved alchemical marks distinguish items sharing a material.
    for k in range(3):
        x=112+16*k; y=230
        v=seed>>(3*k)&7
        d.regular_polygon((x,y,5),3+v%4,rotation=v*15,outline=GOLD)
        if v&4:d.point((x,y),fill=PALE)
    return pic

def kind_for(name):
    if re.fullmatch(r'(?:[A-Za-z]*Potion[A-Za-z]*|Elixir)',name,re.I) and not name.startswith(('Personal','PotionSavant')):return 'flask'
    if re.fullmatch(r'(?:RingOf[A-Za-z]+|[A-Za-z]+Ring(?:Of[A-Za-z]+)?)',name):return 'ring'
    if 'Amulet' in name and 'Event' not in name:return 'pendant'

def main():
    manifest=PAYLOAD/'manifest.json'
    rows=json.loads(manifest.read_text())
    preview=[]
    for file in ['resources','sharedassets1','sharedassets2']:
        env=UnityPy.load(str(DATA/(file+'.assets')))
        for o in env.objects:
            if o.type.name!='Texture2D':continue
            name=o.peek_name() or ''
            kind=kind_for(name)
            if not kind:continue
            t=o.read()
            if t.m_Width!=t.m_Height:continue
            stream=t.m_StreamData
            if not stream.path:continue
            key=f'{file}-{o.path_id}.z'
            if any(row[6]==key for row in rows):continue
            im=draw_icon(name,kind).resize((t.m_Width,t.m_Height),Image.Resampling.LANCZOS)
            preview.append((name,im.resize((96,96),Image.Resampling.LANCZOS)))
            parts=[]
            for level in range(t.m_MipCount):
                block,fmt=image_to_texture2d(im,t.m_TextureFormat)
                assert fmt==t.m_TextureFormat
                parts.append(block)
                im=im.resize(tuple(max(1,x//2) for x in im.size),Image.Resampling.LANCZOS)
            new=b''.join(parts)
            with (DATA/stream.path).open('rb') as fp:
                fp.seek(stream.offset); old=fp.read(stream.size)
            assert len(old)==len(new)
            delta=bytes(a^b for a,b in zip(old,new))
            (PAYLOAD/'patches'/key).write_bytes(zlib.compress(delta,6))
            rows.append([name,stream.path,stream.offset,len(old),hashlib.sha256(old).hexdigest(),hashlib.sha256(new).hexdigest(),key])
    if preview:
        manifest.write_text(json.dumps(rows))
    print(len(preview),'icons')
if __name__=='__main__':main()
