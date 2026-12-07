"""Transfer one illustrated model sheet to the original AlphaWolf rig and two key poses."""
import hashlib,json,struct
import numpy as np
from PIL import Image,ImageDraw,ImageOps
from UnityPy.export.Texture2DConverter import parse_image_data,image_to_texture2d
from bundle_art import DATA,PKG,ROOT,layout,slices,publish,sha
from combat_bindings import load_metadata
from verify_bundle import verify

def model_sheet():
    im=Image.open(ROOT/'AlphaWolf-poses.png').convert('RGBA')
    a=np.array(im); rgb=a[:,:,:3].astype(float)
    magenta=np.minimum(rgb[:,:,0],rgb[:,:,2])-rgb[:,:,1]
    a[:,:,3]=np.clip((118-magenta)*5,0,255)
    # Remove spill in antialiased fur and discard the blank brand margin.
    boundary=(magenta>39)&(a[:,:,3]>0)
    for c in [0,2]:a[:,:,c][boundary]=np.minimum(a[:,:,c][boundary],np.clip(rgb[:,:,1][boundary]+39,0,255))
    return Image.fromarray(a)

def cut(sheet,box):
    scale=sheet.width/600
    return sheet.crop(tuple(round(v*scale) for v in box))

def write_range(src,blocks,touched,pos,old,new):
    assert len(old)==len(new)
    consumed=0
    for i,b,lo,hi in slices(src,blocks,pos,pos+len(old)):
        assert b[lo:hi]==old[consumed:consumed+hi-lo]
        if i not in touched:touched[i]=bytearray(b)
        touched[i][lo:hi]=new[consumed:consumed+hi-lo];consumed+=hi-lo

def main():
    file=next(DATA.rglob('defaultlocalgroup_assets_all*.bundle'))
    base=json.loads((PKG/'bundle-combat.json').read_text())
    with file.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==base['new']
    cab,env=load_metadata(file);sheet=model_sheet()
    textures={o.path_id:o for o in env.objects if o.type.name=='Texture2D' and o.peek_name() in ('AlphaWolfAttack','AlphaWolfHit','AlphaWolfIdle')}
    touched={};items=[];preview=[]
    parts={'Ebene 78':(193,4,250,59),'Ebene 81':(232,11,296,75),'Ebene 100':(351,53,441,96),'Ebene 94':(284,30,346,71)}
    with file.open('rb') as src:
        blocks,nodes,tail,hp,tp,start=layout(src);pages={}
        for ident,o in textures.items():
            t=o.read();st=t.m_StreamData;pos=nodes[st.path.rsplit('/',1)[-1]][0]+st.offset
            raw=b''.join(b[lo:hi] for _,b,lo,hi in slices(src,blocks,pos,pos+st.size))
            pages[ident]=(t,pos,raw,parse_image_data(raw,t.m_Width,t.m_Height,t.m_TextureFormat,o.version,0,None,True).convert('RGBA'))
        for o in env.objects:
            if o.type.name!='Sprite':continue
            s=o.read();tpointer=s.m_RD.texture
            if tpointer.m_FileID or tpointer.m_PathID not in pages:continue
            t,_,_,page=pages[tpointer.m_PathID];r=s.m_RD.textureRect;w,h=round(r.width),round(r.height)
            xy=(round(r.x),page.height-round(r.y+r.height));oldtile=page.crop((*xy,xy[0]+w,xy[1]+h))
            if t.m_Name=='AlphaWolfIdle':
                if s.m_Name not in parts:continue
                # Keep bone weights, contour and transparent padding of each independently moving piece.
                box=oldtile.getchannel('A').getbbox();ow,oh=box[2]-box[0],box[3]-box[1]
                art=cut(sheet,parts[s.m_Name]);art=art.crop(art.getbbox()).resize((ow,oh),Image.Resampling.LANCZOS)
                tile=oldtile.copy();tile.paste(art,box[:2],art);tile.putalpha(oldtile.getchannel('A'));page.paste(tile,xy)
            else:
                is_attack=t.m_Name=='AlphaWolfAttack'
                art=cut(sheet,(148,122,447,227) if is_attack else (176,229,446,336))
                art=art.crop(art.getbbox())
                art.thumbnail((w-4,h-4),Image.Resampling.LANCZOS)
                tile=Image.new('RGBA',(w,h));tile.paste(art,((w-art.width)//2,h-2-art.height));page.paste(tile,xy)
                preview.append((t.m_Name,tile))
                assert not s.m_Bones
                old=o.get_raw_data();verts=s.m_RD.m_VertexData.m_DataSize;indices=bytes(s.m_RD.m_IndexBuffer)
                assert old.count(verts)==old.count(indices)==1 and len(indices)>=12
                corners=[(-w/2,-h/2),(-w/2,h/2),(w/2,h/2),(w/2,-h/2)]
                assert s.m_Pivot.x==s.m_Pivot.y==.5
                quad=b''.join(struct.pack('<fff',x/s.m_PixelsToUnits,y/s.m_PixelsToUnits,0) for x,y in corners)
                new=old.replace(verts,quad+verts[len(quad):]).replace(indices,struct.pack('<6H',0,1,2,0,2,3)+bytes(len(indices)-12))
                pos=nodes[cab][0]+o.byte_start;write_range(src,blocks,touched,pos,old,new)
                items.append([t.m_Name+'_mesh',o.path_id,sha(new),pos,len(new)])
        for ident,(t,pos,raw,page) in pages.items():
            levels=[]
            for i in range(t.m_MipCount):
                blob,fmt=image_to_texture2d(page,t.m_TextureFormat);assert fmt==t.m_TextureFormat
                levels.append(blob);page=page.resize(tuple(max(1,x//2) for x in page.size),Image.Resampling.LANCZOS)
            new=b''.join(levels);write_range(src,blocks,touched,pos,raw,new);items.append([t.m_Name,ident,sha(new),pos,len(new)])
        assert len(items)==5
        target=PKG/'bundle-wolf.json'
        publish(src,file,blocks,tail,hp,tp,start,touched,items,'wolf-block-',target)
    spec=verify(json.loads(target.read_text()));target.write_text(json.dumps(spec))
    board=Image.new('RGB',(620,450),'#343447');d=ImageDraw.Draw(board)
    for i,(name,tile) in enumerate(sorted(preview)):
        art=tile.crop(tile.getbbox());art.thumbnail((550,190),Image.Resampling.LANCZOS);board.paste(art,(24,225*i+4),art);d.text((24,225*i+198),name,fill='#faf0d8')
    board.save(ROOT/'Release/AlphaWolf-Combat.jpg',quality=94)
if __name__=='__main__':main()
