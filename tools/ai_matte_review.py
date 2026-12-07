from rembg import new_session,remove
from PIL import Image
import argparse
from pathlib import Path

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--source',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--model',default='isnet-anime')
    args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    session=new_session(args.model,providers=['CPUExecutionProvider'])
    for source in sorted(args.source.glob('*/*.png'),key=lambda f:(f.parent.name!='Misasa',str(f))):
        with Image.open(source) as file:
            art=file.convert('RGBA')
        background=Image.new('RGBA',art.size,'white')
        background.alpha_composite(art)
        mask=remove(background.convert('RGB'),session=session,only_mask=True)
        mask.save(args.output/(source.parent.name+'-'+source.name.split('-')[0]+'.png'))
        print('Segmented:',source.parent.name,source.name,flush=True)
if __name__=='__main__':main()
