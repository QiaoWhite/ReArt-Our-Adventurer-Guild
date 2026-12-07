"""Build explicit dialogue mouth frames from the six selected new portraits."""
import argparse
import json
import hashlib
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from art_matte import clean_white_matte

FACES = {
    'Fiola/Angry': (105,99), 'Fiola/Custom': (128,116), 'Fiola/Happy': (104,106),
    'Fiola/Normal': (82,105), 'Fiola/Sad': (109,110), 'Fiola/SadSmile': (103,99),
    'Fiola/Serious': (146,94), 'Fiola/Smiling': (98,106), 'Fiola/Worried': (92,110),
    'Misasa/Normal': (60,112), 'Selene/Angry': (105,118), 'Selene/Normal': (105,117),
    'Selene/Smiling': (101,117), 'Shen/Normal': (144,86), 'Shen/Smiling': (115,88),
    'Yu/Custom': (110,114), 'Yu/Normal': (140,94)
}
ALIASES={'Fiola': {'Custom01':'Custom', 'StandardSprite':'Normal'}}

def speech(im, point, phase, open_base):
    """Shape the illustrated lips locally while keeping surrounding linework fixed."""
    src=np.asarray(im,dtype=float)
    width,height=im.size
    display=min(215/(int(.83*width)-int(.17*width)),188/int(.23*height))
    px,py=point
    x=round((px-2)/display)+int(.17*width)
    y=round(py/display)
    rx,ry=max(5,round(10/display)),max(5,round(8/display))
    rect=(x-rx*2,y-ry*2,x+rx*2+1,y+ry*2+1)
    if not (rect[0]>=0 and rect[1]>=0 and rect[2]<=width and rect[3]<=height and src[y,x,3]>240):
        raise ValueError("Lip guide outside opaque artwork: %r" % (point,))
    patch=np.array(im.crop(rect));yy,xx=np.indices(patch.shape[:2])
    dx=(xx-rx*2)/rx;dy=(yy-ry*2)/ry
    spread=[.7,1.05,1.3,1.55][phase] if open_base else [1,1.12,1.32,1.45][phase]
    fade=np.clip(1-np.maximum(np.abs(dx)*.68,np.abs(dy)*.69),0,1)
    from_y=np.rint(yy+(ry*2-yy)*(1-1/spread)*fade).astype(int)
    shifted=patch[from_y,xx]
    im=im.copy();im.paste(Image.fromarray(shifted),rect[:2])
    if phase>0 and not open_base:
        mouth=Image.new('RGBA',patch.shape[1::-1]);draw=ImageDraw.Draw(mouth)
        half_width=round(rx*[0,.35,.48,.48][phase])
        half_height=max(1,round(ry*[0,.13,.22,.33][phase]))
        cx,cy=rx*2,ry*2
        draw.polygon([(cx-half_width,cy-1),(cx,cy-half_height),(cx+half_width,cy-1),
                      (cx+half_width//2,cy+half_height),(cx-half_width//2,cy+half_height)],
                     fill=(96,55,58,216))
        if phase>=2:draw.ellipse((cx-half_width//2,cy,cx+half_width//2,cy+half_height),fill=(193,108,107,235))
        im.alpha_composite(mouth.filter(ImageFilter.GaussianBlur(max(.4,rx*.035))),rect[:2])
    return im

def clean(im, character, emotion):
    im=im.convert('RGBA')
    a=np.array(im)
    h,w=a.shape[:2]
    # Manually reviewed bounding regions on the two source sheets which contain stray marks.
    if character=='Misasa':
        a[round(h*.956):,round(w*.865):,3]=0
    if character=='Shen' and emotion=='Smiling':
        a[round(.5*h):round(.72*h),:round(.115*w),3]=0
        a[round(.68*h):round(.83*h),round(.93*w):,3]=0
    return Image.fromarray(a)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--sources',type=Path,required=True)
    parser.add_argument('--atlas-exports',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--matte-plan',type=Path,default=Path(__file__).resolve().parents[1]/'ArtSources/npc_matte_seeds.json')
    args=parser.parse_args()
    mattes=json.loads(args.matte_plan.read_text())
    preview={}
    root=args.output;root.mkdir(parents=True,exist_ok=True);plan={}
    for character in ('Fiola','Selene','Shen','Yu','Witch','Misasa'):
        meta=json.loads((args.atlas_exports/character/'character.json').read_text(encoding='utf-8-sig'))
        files={}
        for emotion,names in meta['groups'].items():
            source_group=ALIASES.get(character,{}).get(emotion,emotion)
            path=args.sources/character/(source_group+'-00-doubao.png')
            entry=mattes[character+'/'+source_group]
            if hashlib.sha256(path.read_bytes()).hexdigest()!=entry['sha256']:
                raise ValueError('Matte plan was marked for a different source: '+str(path))
            prepared=clean(Image.open(path),character,source_group)
            original=clean_white_matte(prepared,entry['background_seeds'],character,source_group)
            preview[character+'/'+source_group]=(prepared,original)

            for index,name in enumerate(names):
                im=original
                if len(names)>1:
                    phase=index if len(names)==4 else [0,2,3][index]
                    im=speech(original,FACES[character+'/'+source_group],phase,source_group=='Happy')
                target=root/character/(name+'.png');target.parent.mkdir(exist_ok=True);im.save(target)
                files[name]=target.relative_to(root).as_posix()
        plan[character]={'atlas':meta['atlas'],'frames':files,'groups':meta['groups']}
        print(character,len(files))
    (root/'frame-plan.json').write_text(json.dumps(plan,indent=2))
    for alt in ('#25243b','#e6d7c2'):
        board=Image.new('RGB',(1200,((len(preview)+3)//4)*247),alt);draw=ImageDraw.Draw(board)
        for i,(key,stages) in enumerate(sorted(preview.items())):
            x,y=300*(i%4),247*(i//4)
            for j,art in enumerate(stages):
                crop=art.crop((0,0,art.width,round(art.height*.47)))
                crop.thumbnail((145,219),Image.Resampling.LANCZOS)
                board.paste(crop,(x+j*150+(150-crop.width)//2,y),crop)
            draw.text((x+8,y+223),key+'  before / corrected',
                      fill='#f6efe4' if alt=='#25243b' else '#2c2540')
        board.save(root/('matte-dark.jpg' if alt=='#25243b' else 'matte-light.jpg'),quality=94)

if __name__=='__main__':main()

