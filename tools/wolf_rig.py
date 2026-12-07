"""Fit painted anatomical regions to every independently skinned idle layer."""
import json,hashlib
import numpy as np
from PIL import Image,ImageDraw,ImageChops
from wolf_art import model_sheet,write_range
from bundle_art import DATA,ROOT,PKG,layout,slices,publish,sha
from combat_bindings import load_metadata
from verify_bundle import verify
from UnityPy.export.Texture2DConverter import parse_image_data,image_to_texture2d

REGIONS={
 '74':[(205,3),(213,15),(216,27),(210,27)],
 '76':[(211,3),(219,14),(225,28),(215,25)],
 '78':[(194,47),(201,37),(208,30),(213,27),(224,25),(237,18),(232,32),(244,32),(233,41),(234,55),(227,63),(218,56),(214,51),(206,58),(199,54)],
 '81':[(224,29),(239,14),(251,6),(265,4),(261,10),(279,8),(276,14),(293,19),(283,28),(292,33),(278,48),(272,66),(257,75),(242,68),(228,63),(230,47),(238,37)],
 '94':[(273,25),(292,23),(315,30),(340,34),(349,40),(347,62),(335,69),(319,61),(301,64),(276,73),(268,66)],
 '100':[(344,40),(368,47),(388,59),(409,66),(427,69),(439,84),(415,80),(405,86),(384,87),(362,75),(349,61)],
 '96':[(265,78),(278,78),(274,91),(269,105),(266,116),(258,120),(249,120),(247,116),(256,112),(260,99)],
 '98':[(246,72),(262,73),(252,93),(246,108),(241,117),(226,119),(228,114),(237,110),(243,92)],
 '90':[(356,106),(371,106),(375,115),(373,120),(357,120),(356,116)],
 '84':[(322,107),(334,106),(336,112),(335,118),(320,119),(321,114)],
 '92':[(346,76),(355,79),(366,86),(370,106),(360,108),(355,90),(344,86)],
 '88':[(314,61),(327,62),(336,74),(345,80),(342,90),(327,87),(315,81)],
 '86':[(337,46),(344,48),(347,64),(350,76),(357,81),(365,85),(361,94),(346,87),(330,81),(328,71)]}
def fit_layer(sheet,points,old):
    scale=sheet.width/600;mask=Image.new('L',sheet.size)
    ImageDraw.Draw(mask).polygon([(round(x*scale),round(y*scale)) for x,y in points],fill=255)
    mask=ImageChops.multiply(mask,sheet.getchannel('A'));art=sheet.crop(mask.getbbox());m=mask.crop(mask.getbbox())
    rgb=np.array(art)[:,:,:3];a=np.array(m)>80
    original=np.array(old);valid=original[:,:,3]>0
    oy,ox=np.where(valid);ys=np.where(a.any(axis=1))[0]
    for y in range(oy.min(),oy.max()+1):
        xs=np.flatnonzero(valid[y])
        if not len(xs):continue
        sy=ys[round((y-oy.min())/max(1,oy.max()-oy.min())*(len(ys)-1))]
        sx=np.flatnonzero(a[sy])
        coord=(xs-xs.min())/max(1,xs.max()-xs.min())*(len(sx)-1)
        colors=rgb[sy,sx[np.rint(coord).astype(int)]].astype(float)
        inside=original[y,xs,:3].astype(float)
        # Fade a sliver of source ink into the outline where the PSD mesh tapers.
        dark=(inside.max(axis=1)<65)[:,None]
        original[y,xs,:3]=np.uint8(np.where(dark,colors*.66+inside*.34,colors))
    return Image.fromarray(original)
def main():
    path=next(DATA.rglob('defaultlocalgroup_assets_all*.bundle'))
    previous=json.loads((PKG/'bundle-wolf.json').read_text())
    with path.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==previous['new']
    _,env=load_metadata(path);sheet=model_sheet();seen=set()
    with path.open('rb') as src:
        blocks,nodes,tail,hp,tp,start=layout(src)
        o=next(q for q in env.objects if q.type.name=='Texture2D' and q.peek_name()=='AlphaWolfIdle')
        t=o.read();st=t.m_StreamData;pos=nodes[st.path.rsplit('/',1)[-1]][0]+st.offset
        raw=b''.join(b[l:h] for _,b,l,h in slices(src,blocks,pos,pos+st.size))
        page=parse_image_data(raw,t.m_Width,t.m_Height,t.m_TextureFormat,o.version,0,None,True).convert('RGBA')
        for q in env.objects:
            if q.type.name!='Sprite':continue
            s=q.read()
            if s.m_RD.texture.m_FileID or s.m_RD.texture.m_PathID!=o.path_id:continue
            key=s.m_Name.split()[-1];seen.add(key);r=s.m_RD.textureRect
            box=(round(r.x),page.height-round(r.y+r.height),round(r.x+r.width),page.height-round(r.y))
            page.paste(fit_layer(sheet,REGIONS[key],page.crop(box)),box)
        assert seen==set(REGIONS)
        levels=[]
        for i in range(t.m_MipCount):
            level,fmt=image_to_texture2d(page,t.m_TextureFormat);assert fmt==t.m_TextureFormat
            levels.append(level);page=page.resize(tuple(max(1,x//2) for x in page.size),Image.Resampling.LANCZOS)
        new=b''.join(levels);touched={};write_range(src,blocks,touched,pos,raw,new)
        result=PKG/'bundle-wolf-rig.json'
        publish(src,path,blocks,tail,hp,tp,start,touched,[[t.m_Name,o.path_id,sha(new),pos,len(new)]],'rig-block-',result)
    spec=verify(json.loads(result.read_text()));result.write_text(json.dumps(spec))
if __name__=='__main__':main()
