"""Prove annotated hair gaps remain transparent after Unity texture compression."""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw
from npc_speech_frames import ALIASES
from qc_sheet import AtlasSource, visible_bounds

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--game',type=Path,required=True)
    p.add_argument('--before-game',type=Path,required=True)
    p.add_argument('--frames',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    repo=Path(__file__).resolve().parents[1]
    plan=json.loads((args.frames/'frame-plan.json').read_text())
    marks=json.loads((repo/'ArtSources/npc_matte_seeds.json').read_text())
    checked=0
    results=[]
    previews=[]
    for character,item in plan.items():
        meta=json.loads((repo/'ArtSources/NPC-Groups'/character/'character.json').read_text())
        reps=[names[0] for g,names in item['groups'].items() if g!='StandardSprite']
        for container in meta['containers']:
            frames=AtlasSource(args.game,container,item['atlas']).frames(reps)
            for group,names in item['groups'].items():
                if group=='StandardSprite':
                    continue
                emotion=ALIASES.get(character,{}).get(group,group)
                frame=names[0]
                original=Image.open(args.frames/item['frames'][frame])
                box=original.getchannel('A').getbbox()
                output=frames[frame]['image']
                width,height=output.size
                scale=min(width/(box[2]-box[0]),height/(box[3]-box[1]))
                source_w=round((box[2]-box[0])*scale)
                source_h=round((box[3]-box[1])*scale)
                for sx,sy in marks[character+'/'+emotion]['background_seeds']:
                    x=round((sx-box[0])*scale)+(width-source_w)//2
                    y=round((sy-box[1])*scale)+height-source_h
                    if not (1<=x<width-1 and 1<=y<height-1):
                        continue
                    alpha=output.getchannel('A').crop((x-1,y-1,x+2,y+2))
                    low,high=alpha.getextrema()
                    checked+=1
                    if low>15:
                        results.append((character,emotion,container,sx,sy,low,high))
            if character=='Misasa':
                before=AtlasSource(args.before_game,container,item['atlas']).frames(reps)[reps[0]]['image']
                after=frames[reps[0]]['image']
                previews.append((container,before,after))
            del frames
    print('Approved seed sites checked after decoding (all actual containers):',checked)
    print('Seed sites without a transparent neighbor:',len(results))
    for fail in results:
        print(fail)
    board=Image.new('RGB',(800,360*len(previews)),'#2b283e')
    draw=ImageDraw.Draw(board)
    for row,(container,before,after) in enumerate(previews):
        for col,im in enumerate((before,after)):
            bbox=visible_bounds(im)
            h=round((bbox[3]-bbox[1])*.46)
            art=im.crop((bbox[0],bbox[1],bbox[2],bbox[1]+h))
            art.thumbnail((390,326),Image.Resampling.LANCZOS)
            x=400*col+(400-art.width)//2
            y=360*row+4
            board.paste(art,(x,y),art)
            draw.text((400*col+14,y+330),container+(' / previous' if not col else ' / corrected'),fill='#f7ead1')
    board.save(args.output,quality=95)
    if any(item[0]=='Misasa' for item in results):
        raise SystemExit('Misasa still has opaque pixels at reviewed gap centers')
if __name__=='__main__':main()
