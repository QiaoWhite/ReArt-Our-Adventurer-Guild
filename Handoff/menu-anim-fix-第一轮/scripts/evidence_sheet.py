"""Build texture-state evidence sheet (before/after) and annotated current screenshot."""
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

OUT = Path(r"F:/dsh-tmp/menu-anim-fix/out/evidence")
OUT.mkdir(parents=True, exist_ok=True)
TEX = Path(r"F:/dsh-tmp/menu-anim-fix/out/tex")

def alpha_stats(img):
    a = np.asarray(img.convert("RGBA"))[:, :, 3]
    return int((a > 0).sum()), a.size, float(a.mean())

def on_checker(img, box_w, box_h):
    img = img.convert("RGBA")
    img.thumbnail((box_w, box_h), Image.LANCZOS)
    bg = Image.new("RGBA", (box_w, box_h), (40, 40, 46, 255))
    dr = ImageDraw.Draw(bg)
    step = 16
    for y in range(0, box_h, step):
        for x in range(0, box_w, step):
            if (x // step + y // step) % 2 == 0:
                dr.rectangle([x, y, x + step - 1, y + step - 1], fill=(58, 58, 66, 255))
    bg.alpha_composite(img, ((box_w - img.width) // 2, (box_h - img.height) // 2))
    return bg.convert("RGB")

items = [
    ("MainMenuCharacter1V3 (42) swordswoman / 5 layers", "c1_42-now.png", "c1_42-orig.png"),
    ("MainMenuCharacter2V3 (43) mage / 7 layers", "c2_43-now.png", "c2_43-orig.png"),
    ("MainMenuCharacter3V3 (45) archer / 4 layers", "c3_45-now.png", "c3_45-orig.png"),
    ("MainMenuCharacter4V3 (46) rogue / 6 layers", "c4_46-now.png", "c4_46-orig.png"),
    ("MainMenuV3Grass (421) static grass", "grass421-now.png", "grass421-orig.png"),
    ("MainMenuV3 (634) menu background", "bg634-now.png", "bg634-orig.png"),
]
pad = 14
box_w, box_h = 360, 260
row_h = box_h + 46
W = 900
H = pad + len(items) * row_h + 40
sheet = Image.new("RGB", (W, H), (16, 16, 20))
dr = ImageDraw.Draw(sheet)
dr.text((pad, 12), "Main menu texture pages: installed (left) vs candidate restore (right)", fill=(235, 235, 240))
y = 34
for label, before_name, after_name in items:
    b = Image.open(TEX / before_name)
    a = Image.open(TEX / after_name)
    bn, bt, bm = alpha_stats(b)
    an, at, am = alpha_stats(a)
    sheet.paste(on_checker(b, box_w, box_h), (40, y + 18))
    sheet.paste(on_checker(a, box_w, box_h), (480, y + 18))
    dr.text((pad, y + 2), label, fill=(220, 220, 230))
    dr.text((40, y + box_h + 20), "installed: alpha>0 %d / %d (mean %.1f)" % (bn, bt, bm), fill=(255, 170, 170))
    dr.text((480, y + box_h + 20), "candidate: alpha>0 %d / %d (mean %.1f)" % (an, at, am), fill=(170, 255, 180))
    y += row_h
sheet.save(OUT / "menu-texture-pages-before-after.png")
print("saved", OUT / "menu-texture-pages-before-after.png")

# annotated current in-game screenshot
shot = Image.open(r"F:/Program Files/Steam/steamapps/common/Our Adventurer Guild/GuildRepaint/Release/InGame-characters10-MainMenu.png").convert("RGB")
dr = ImageDraw.Draw(shot)
dr.rectangle([560, 250, 1260, 700], outline=(255, 70, 70), width=3)
dr.text((566, 228), "four characters are baked into MainMenuV3 (634); pages 42/43/45/46 alpha=0 -> no animated layers", fill=(255, 120, 120))
dr.rectangle([820, 640, 1275, 718], outline=(80, 200, 255), width=3)
dr.text((700, 722) if False else (620, 700), "", fill=(80, 200, 255))
shot.save(OUT / "menu-current-annotated.png")
print("saved", OUT / "menu-current-annotated.png")
