import sys, time
sys.path.insert(0,'.')
from gen_art import generate
base = "japanese fantasy RPG character art, adult woman, long straight blonde hair with side bangs, thin round glasses, white puffy-sleeve blouse, brown corset, long gray skirt, gentle smile, standing, 2D anime cel shading, clean lineart, flat color blocks, white background, visual novel sprite, full body"
tests = [
 ('style_a', base + ", detailed soft cel shading, high quality anime illustration", 768, 1344),
 ('style_c', "character design sheet, three standing poses of the same woman: " + base + ", magenta background, poses side by side, full body", 1536, 1024),
 ('style_d', base + ", 1990s anime aesthetic, cell painting, ghibli style soft shading", 768, 1344),
]
for name,prompt,w,h in tests:
    for attempt in range(3):
        t=time.time()
        try:
            p=generate(prompt,w,h,seed=101,out='/f/dsh-tmp/guildwork/gen/test_%s.jpg'%name,retries=1)
            print(name, 'OK', p, round(time.time()-t,1), flush=True); break
        except Exception as e:
            print(name, 'try', attempt, str(e)[:100], round(time.time()-t,1), flush=True)
            time.sleep(8)
