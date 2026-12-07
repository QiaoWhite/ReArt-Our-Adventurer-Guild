"""Render the retail renderer's post-install geometry and decoded wolf textures in bind pose."""
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from combat_bindings import load_metadata,DATA,ROOT
from bundle_art import layout,slices
from UnityPy.export.Texture2DConverter import parse_image_data
from UnityPy.helpers.MeshHelper import MeshHandler

def main():
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--bundle',type=Path)
    args=parser.parse_args()
    path=args.bundle or next(DATA.rglob('defaultlocalgroup_assets_all*.bundle'))
    _,env=load_metadata(path)
    objs={o.path_id:o for o in env.objects}
    textures={}
    with path.open('rb') as src:
        blocks,nodes,*_=layout(src)
        for o in objs.values():
            if o.type.name!='Texture2D' or o.peek_name() not in ('AlphaWolfIdle','AlphaWolfAttack','AlphaWolfHit'):continue
            t=o.read();st=t.m_StreamData;pos=nodes[st.path.rsplit('/',1)[-1]][0]+st.offset
            raw=b''.join(b[lo:hi] for _,b,lo,hi in slices(src,blocks,pos,pos+st.size))
            textures[o.path_id]=parse_image_data(raw,t.m_Width,t.m_Height,t.m_TextureFormat,o.version,0,None,True).convert('RGBA')
    owner=next(o.read() for o in objs.values() if o.type.name=='Animator' and o.read().m_GameObject.deref().peek_name()=='AlphaWolf')
    go=owner.m_GameObject.deref_parse_as_object()
    trans=next(c.component.deref_parse_as_object() for c in go.m_Component if c.component.deref().type.name=='Transform')
    groups={}
    def walk(tr,parent,npath):
        go=tr.m_GameObject.deref_parse_as_object()
        rot=tr.m_LocalRotation;sc=tr.m_LocalScale;pos=tr.m_LocalPosition
        local=np.array([[(1-2*(rot.y**2+rot.z**2))*sc.x,2*(rot.x*rot.y-rot.z*rot.w)*sc.y,pos.x],[2*(rot.x*rot.y+rot.z*rot.w)*sc.x,(1-2*(rot.x**2+rot.z**2))*sc.y,pos.y],[0,0,1]])
        world=parent@local
        for c in go.m_Component:
            if c.component.deref().type.name!='SpriteRenderer':continue
            sr=c.component.deref_parse_as_object()
            if sr.m_Sprite.m_FileID or not sr.m_Sprite.m_PathID:continue
            s=sr.m_Sprite.deref_parse_as_object();tp=s.m_RD.texture
            if tp.m_PathID not in textures or tp.m_FileID:continue
            page=textures[tp.m_PathID];r=s.m_RD.textureRect;rect=s.m_Rect
            tile=page.crop((round(r.x),page.height-round(r.y+r.height),round(r.x+r.width),page.height-round(r.y)))
            mesh=MeshHandler(s.m_RD,s.object_reader.version);mesh.process()
            ppu=s.m_PixelsToUnits
            mat=np.array([[1/ppu,0,-s.m_Pivot.x*rect.width/ppu],[0,-1/ppu,(1-s.m_Pivot.y)*rect.height/ppu],[0,0,1]])
            pix=world@mat
            if not s.m_Bones:
                mask=Image.new('L',tile.size);draw=ImageDraw.Draw(mask)
                vertices=mesh.m_Vertices
                for sub in mesh.get_triangles():
                    for a,b,cid in sub:
                        pts=[(vertices[i][0]*ppu+rect.width*s.m_Pivot.x,(1-s.m_Pivot.y)*rect.height-vertices[i][1]*ppu) for i in (a,b,cid)]
                        if len(set(pts))==3:draw.polygon(pts,fill=255)
                from PIL import ImageChops
                old=tile.getchannel('A');clipped=ImageChops.multiply(old,mask)
                assert np.asarray(clipped,dtype=float).sum()>=np.asarray(old,dtype=float).sum()*.995
                tile.putalpha(clipped)
            groups.setdefault(tp.deref().peek_name(),[]).append((sr.m_SortingOrder,pix,tile))
        for p in tr.m_Children:walk(p.deref_parse_as_object(),world,npath+'/'+go.m_Name)
    walk(trans,np.eye(3),'')
    board=Image.new('RGB',(620,630),'#343447');d=ImageDraw.Draw(board)
    for row,name in enumerate(('AlphaWolfIdle','AlphaWolfAttack','AlphaWolfHit')):
        stack=groups[name];corners=[]
        for _,m,t in stack:
            corners.extend([(m@np.array([x,y,1]))[:2] for x in [0,t.width] for y in [0,t.height]])
        low=np.min(corners,axis=0);high=np.max(corners,axis=0)
        k=min(560/(high[0]-low[0]),176/(high[1]-low[1]))
        view=np.array([[k,0,24-k*low[0]],[0,-k,10+k*high[1]],[0,0,1]])
        canvas=Image.new('RGBA',(620,195))
        for _,m,t in sorted(stack,key=lambda v:v[0]):
            coeff=np.linalg.inv(view@m)[:2].reshape(-1)
            layer=t.transform(canvas.size,Image.Transform.AFFINE,coeff,Image.Resampling.BICUBIC)
            canvas.alpha_composite(layer)
        board.paste(canvas,(0,row*210),canvas);d.text((24,row*210+190),name+'   /   '+str(len(stack))+' renderer(s)',fill='#fff3d4')
    board.save(ROOT/'Release/AlphaWolf-Readback.jpg',quality=93)
if __name__=='__main__':main()
