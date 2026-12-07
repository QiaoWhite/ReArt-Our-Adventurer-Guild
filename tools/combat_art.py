"""Paint cel shadows, cool rim lighting and warm ivory highlights inside original combat silhouettes."""
import csv,json,re,hashlib
import numpy as np
from PIL import Image,ImageFilter,ImageDraw
from UnityPy.export.Texture2DConverter import parse_image_data,image_to_texture2d
from bundle_art import DATA,PKG,ROOT,layout,slices,publish,sha
from combat_bindings import load_metadata
from verify_bundle import verify

def paint(im,theme):
    im=im.convert('RGBA')
    px=np.asarray(im,dtype=float)/255
    rgb=px[:,:,:3];alpha=px[:,:,3]
    luma=rgb@np.array([.25,.6,.15])
    # Shaded bands use the existing pose's contours, so moving parts retain their highlights.
    knots=[0,.12,.30,.48,.66,.82,.95,1]
    shades=np.array(theme)/255
    out=np.stack([np.interp(luma,knots,shades[:,k]) for k in range(3)],axis=-1)
    saturation=rgb.max(axis=2)-rgb.min(axis=2)
    chroma=rgb-luma[:,:,None]
    out+=chroma*(.30+.63*saturation[:,:,None])
    edge=np.asarray(im.getchannel('A').filter(ImageFilter.MinFilter(5)),dtype=float)/255
    rim=(alpha-edge)*np.clip(luma*1.5,0,1)
    out+=rim[:,:,None]*np.array([.03,.075,.085])
    return Image.fromarray(np.dstack((np.uint8(np.clip(out,0,1)*255),np.uint8(np.rint(alpha*255)))))
THEMES={
    'wolf':[(23,22,46),(41,44,77),(53,78,126),(73,111,153),(109,159,187),(157,202,212),(221,233,227),(255,244,214)],
    'spider':[(29,17,42),(53,29,66),(84,39,86),(121,54,100),(155,77,110),(194,119,129),(235,179,153),(255,231,191)],
    'goblin':[(29,25,35),(43,48,54),(56,77,76),(78,105,89),(116,136,98),(163,169,119),(213,199,144),(255,234,191)]}
def main():
    bundle=next(DATA.rglob('defaultlocalgroup_assets_all*.bundle'))
    spec=json.loads((PKG/'bundle.json').read_text())
    with bundle.open('rb') as fp:assert hashlib.file_digest(fp,'sha256').hexdigest()==spec['new']
    _,env=load_metadata(bundle);touched={};matched=[];thumbs=[]
    with bundle.open('rb') as src:
        blocks,nodes,tail,hp,tp,start=layout(src)
        for o in env.objects:
            if o.type.name!='Texture2D':continue
            n=o.peek_name() or ''
            m=re.fullmatch(r'(AlphaWolf|GiantSpider|GoblinGrunt|BanditBrute)(Attack|Idle|Hit)',n)
            if not m:continue
            theme={'AlphaWolf':'wolf','GiantSpider':'spider','GoblinGrunt':'goblin','BanditBrute':'goblin'}[m[1]]
            t=o.read();st=t.m_StreamData
            pos=nodes[st.path.rsplit('/',1)[-1]][0]+st.offset
            parts=list(slices(src,blocks,pos,pos+st.size))
            raw=b''.join(b[lo:hi] for _,b,lo,hi in parts)
            old=parse_image_data(raw,t.m_Width,t.m_Height,t.m_TextureFormat,o.version,0,None,True)
            img=paint(old,THEMES[theme])
            levels=[]
            for i in range(t.m_MipCount):
                block,fmt=image_to_texture2d(img,t.m_TextureFormat);assert fmt==t.m_TextureFormat
                levels.append(block);img=img.resize(tuple(max(1,n//2) for n in img.size),Image.Resampling.LANCZOS)
            new=b''.join(levels);assert len(new)==len(raw)
            decoded=parse_image_data(new,t.m_Width,t.m_Height,t.m_TextureFormat,o.version,0,None,True)
            if m[2]!='Idle':
                pair=[]
                for im in [old,decoded]:
                    im=im.convert('RGBA');im=im.crop(im.getchannel('A').getbbox());im.thumbnail((232,142));pair.append(im)
                thumbs.append((n,pair))
            consumed=0
            for i,b,lo,hi in parts:
                if i not in touched:touched[i]=bytearray(b)
                touched[i][lo:hi]=new[consumed:consumed+hi-lo];consumed+=hi-lo
            matched.append([n,o.path_id,sha(new),pos,len(new)])
        assert len(matched)==12
        target=PKG/'bundle-combat.json'
        publish(src,bundle,blocks,tail,hp,tp,start,touched,matched,'combat-block-',target)
    s=verify(json.loads(target.read_text()));target.write_text(json.dumps(s))
    out=Image.new('RGB',(500,174*len(thumbs)),'#323044');d=ImageDraw.Draw(out)
    for j,(name,pair) in enumerate(sorted(thumbs)):
        for i,img in enumerate(pair):out.paste(img,(8+250*i,174*j),img)
        d.text((10,174*j+147),name+'    original / installed data',fill='#fff2d7')
    out.save(ROOT/'Release/Combat-Poses.jpg',quality=94)
if __name__=='__main__':main()

