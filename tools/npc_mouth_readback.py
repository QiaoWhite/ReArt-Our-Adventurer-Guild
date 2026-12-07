"""Create magnified contact sheets from actual atlas frames and check distinct output."""
from pathlib import Path
from PIL import Image,ImageDraw
import argparse,json,gc
from qc_sheet import AtlasSource
from npc_speech_frames import FACES,ALIASES

def point_in_art(point, size):
    width,height=size
    left=int(.17*width)
    display=min(215/(int(.83*width)-left),188/int(.23*height))
    return ((point[0]-2)/display+left, point[1]/display)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--game',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    root=Path(__file__).resolve().parents[1]
    entries=[]
    for folder in sorted((root/'ArtSources/NPC-Groups').iterdir()):
        character=folder.name
        meta=json.loads((folder/'character.json').read_text(encoding='utf-8-sig'))
        source=AtlasSource(a.game,'main-bundle',meta['atlas'])
        names=[n for group in meta['groups'].values() if len(group)>1 for n in group]
        all_frames=source.frames(names)
        for name,group in meta['groups'].items():
            if len(group)<2:continue
            emotion=ALIASES.get(character,{}).get(name,name)
            with Image.open(root/'ArtSources/NPC'/character/(emotion+'-00-doubao.png')) as art:size=art.size
            point=point_in_art(FACES[character+'/'+emotion],size)
            guide=point[0]/size[0],point[1]/size[1]
            pair=[]
            for sprite in group:
                data=all_frames[sprite];im=data['image']
                x0,y0,x1,y1=data['alpha_bounds']
                x=x0+guide[0]*(x1-x0);y=y0+guide[1]*(y1-y0)
                amount=im.height*.065
                closeup=im.crop((x-amount,y-amount*.62,x+amount,y+amount*.62)).resize((144,88),Image.Resampling.LANCZOS)
                pair.append((sprite,closeup))
            hashes={all_frames[sprite]['sprite_sha256'] for sprite in group}
            if len(hashes)!=len(group):raise ValueError('Decoded duplicate frame: '+character+'/'+name)
            entries.append(pair)
        del all_frames,source
        gc.collect()
    out=Image.new('RGB',(620,112*len(entries)),'#423c4e')
    draw=ImageDraw.Draw(out)
    for row,pair in enumerate(entries):
        for col,(name,im) in enumerate(pair):
            x,y=155*col+6,row*112+3
            out.paste(im,(x,y),im.getchannel('A'))
            draw.text((x,y+91),name,fill='#f8e6ce')
    out.save(a.output,quality=94)
    print('Distinct decoded frames in',len(entries),'mouth sequences')
if __name__=='__main__':main()
