"""Create the Alissa-style Misasa dialogue frames with a chroma and IS-Net matte."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from npc_speech_frames import speech

def prepare(raw, model):
    im=Image.open(raw).convert('RGB')
    a=np.array(im,dtype=np.float32)
    r,g,b=a.transpose(2,0,1)
    magenta=np.minimum(r,b)-g
    strength=np.minimum(r,b)
    key=np.clip((151-strength)/35,0,1)+np.clip((115-magenta)/42,0,1)
    key=np.clip(key,0,1)
    ai=np.asarray(Image.open(model).convert('L'),dtype=np.float32)/255
    if key.shape!=ai.shape:
        raise ValueError('AI mask and original have different sizes')
    # A strong chroma key clears enclosed holes. IS-Net also rejects isolated
    # marks in the blank margin; outside the magenta ramp it cannot thin ink.
    uncertain=(magenta>38)&(strength>98)
    alpha=np.where(uncertain,np.minimum(key,np.clip((ai-.10)*1.35,0,1)),key)
    yy,xx=np.indices(key.shape)
    alpha[(xx>a.shape[1]*.78)&(yy>a.shape[0]*.955)]=0
    # Remove magenta spill from partial pixels and preserve the original
    # colors of opaque costume and skin pixels.
    edge=(alpha>0)&(alpha<.98)&uncertain
    limit=np.maximum(g+36,np.minimum(r,b)*.73)
    a[:,:,0][edge]=np.minimum(r[edge],limit[edge])
    a[:,:,2][edge]=np.minimum(b[edge],limit[edge]+12)
    # Keep olives readable alongside Alissa's brighter color palette.
    cloth=(yy>a.shape[0]*.24)&(yy<a.shape[0]*.56)&(alpha>.95)&(r>g+3)&(g>b+14)&(r-g<43)
    a[:,:,1][cloth]=np.minimum(255,g[cloth]+10)
    a[:,:,0][cloth]=np.maximum(0,r[cloth]-3)
    rgba=np.uint8(np.clip(np.dstack((a,alpha*255)),0,255))
    rgba[rgba[:,:,3]==0,:3]=0
    return Image.fromarray(rgba)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mask',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--source',type=Path)
    p.add_argument('--mouth',type=float,nargs=2,default=(.519,.197))
    args=p.parse_args()
    root=Path(__file__).resolve().parents[1]
    raw=args.source or root/'ArtSources/Style/Misasa-Cel-Revised.png'
    meta=json.loads((root/'ArtSources/NPC-Groups/Misasa/character.json').read_text())
    original=prepare(raw,args.mask)
    w,h=original.size
    scale=min(215/(int(.83*w)-int(.17*w)),188/int(.23*h))
    guide=(round((args.mouth[0]*w-int(.17*w))*scale+2),round(args.mouth[1]*h*scale))
    out=args.output;out.mkdir(parents=True,exist_ok=True)
    paths={}
    for group,names in meta['groups'].items():
        for index,name in enumerate(names):
            image=speech(original,guide,index,False)
            path=out/(name+'.png');image.save(path);paths[name]=path.name
    plan={'Misasa':{'atlas':meta['atlas'],'groups':meta['groups'],'frames':paths}}
    (out/'frame-plan.json').write_text(json.dumps(plan,indent=2))
    thumb=original.copy();thumb.thumbnail((335,630),Image.Resampling.LANCZOS)
    preview=Image.new('RGB',(700,650),'#2a2844')
    preview.paste('#e4d2ba',(350,0,700,650))
    for column in range(2):
        preview.paste(thumb,(350*column+(350-thumb.width)//2,10),thumb)
    preview.save(out/'Misasa-Cel-Preview.jpg',quality=95)
    for path in (raw,args.mask):
        print(path.name,hashlib.sha256(path.read_bytes()).hexdigest())
if __name__=='__main__':main()
