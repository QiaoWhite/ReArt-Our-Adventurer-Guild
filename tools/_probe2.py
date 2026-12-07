import sys, time
sys.path.insert(0,'.')
import guild_assets as ga
a = ga.Archive(ga.main_bundle())
env = a.env()
t=time.time()
infos = ga.atlas_info(env)
print('atlases', len(infos), 'in', round(time.time()-t,1),'s')
for n in ['AlissaSpriteAtlas','Fiola_SpriteAtlas','EyesSpriteAtlas','ClassesSpriteAtlas']:
    if n in infos:
        i = infos[n]
        print(n, 'pages', list(i['pages'])[:2], 'sprites', len(i['sprites']))
        for s in i['sprites'][:2]:
            print('   ', s['name'], s['rect'], s['pivot'], 'bones', len(s['bones']))
cache={}
i = infos['Fiola_SpriteAtlas']
s = i['sprites'][0]
img = ga.sprite_image(s, cache)
print('sprite image', s['name'], img.size, img.mode)
img.save('/f/dsh-tmp/test_sprite.png')
page_img, rec = ga.read_texture(a, i['pages'][list(i['pages'])[0]], cache={})
print('page', rec['name'], page_img.size, 'fmt', rec['format'], 'mips', rec['mips'])
page_img.save('/f/dsh-tmp/test_page.png')
