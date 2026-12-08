"""Render candidate B (background-only golden + restored animated layers)."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
import render_menu as R

W, H = 1282, 721
CLEAN = r"F:/dsh-tmp/guild-clean"
OUT = Path(r"F:/dsh-tmp/menu-anim-fix/out/render")
OUT.mkdir(parents=True, exist_ok=True)
golden = np.asarray(Image.open(r"F:/dsh-tmp/menu-anim-fix/out/tex/bg634-golden.png").convert("RGB"), dtype=np.float64) / 255.0

env, scene = R.load_scene(CLEAN)
units = R.build_units(env, scene)
cache = {}

def render(t):
    return R.render_units(units, env, W, H, t, supersample=2, bg=golden, page_cache=cache)

t0 = render(0.0)
t0.convert("RGB").save(OUT / "menu-bgonly-bindpose-t0.png")
frames = {}
a0 = np.asarray(t0.convert("RGB"), dtype=np.int16)
diffs = {}
for t in (0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5):
    img = render(t)
    img.convert("RGB").save(OUT / ("menu-bgonly-t%.1f.png" % t))
    a = np.asarray(img.convert("RGB"), dtype=np.int16)
    d = np.abs(a - a0).sum(axis=2)
    frames[t] = img
    diffs[str(t)] = {"changed_px_gt12": int((d > 12).sum()), "mean": round(float(d.mean()), 3)}
peak = max(diffs, key=lambda k: diffs[k]["changed_px_gt12"])
print("diffs", json.dumps(diffs))
print("peak", peak)
pk = frames[float(peak)]
pk.convert("RGB").save(OUT / "menu-bgonly-anim-peak.png")
# heatmap
ap = np.asarray(pk.convert("RGB"), dtype=np.int16)
d = np.abs(ap - a0).sum(axis=2)
heat = np.zeros((H, W, 4), dtype=np.uint8)
heat[(d > 12)] = [255, 40, 40, 255]
Image.alpha_composite(t0.convert("RGBA"), Image.fromarray(heat, "RGBA")).convert("RGB").save(OUT / "menu-bgonly-motion-heatmap.png")
# strip
times = [0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5]
tw, th = W // 2, H // 2
sheet = Image.new("RGB", (4 * tw, 2 * (th + 18)), (18, 18, 22))
dr = ImageDraw.Draw(sheet)
for i, t in enumerate(times):
    im = t0 if t == 0.0 else frames[t]
    x, y = (i % 4) * tw, (i // 4) * (th + 18)
    sheet.paste(im.convert("RGB").resize((tw, th), Image.LANCZOS), (x, y + 18))
    dr.text((x + 6, y + 3), "candidate B  t=%.1fs" % t, fill=(240, 240, 240))
sheet.save(OUT / "menu-bgonly-motion-strip.png")
# animation contact sheet with the earlier in-game state as reference
ref = Image.open(r"F:/Program Files/Steam/steamapps/common/Our Adventurer Guild/GuildRepaint/Release/InGame-MainMenu.png").convert("RGB")
refc = ref.crop((0, ref.height - H, W, ref.height)) if ref.height >= H else ref.resize((W, H))
comp = Image.new("RGB", (W, H + 22), (18, 18, 22))
comp.paste(refc.resize((W // 2, H // 2), Image.LANCZOS), (W // 4, 22))
comp2 = Image.new("RGB", (W, H * 2 + 50), (18, 18, 22))
d2 = ImageDraw.Draw(comp2)
d2.text((10, 6), "reference: in-game 2026-12-07 21:12 (6-segment release: background-only sky + original animated layers)", fill=(220, 220, 220))
comp2.paste(refc.resize((W, H), Image.LANCZOS), (0, 24))
d2.text((10, H + 30), "candidate B offline render (same layers, decode from level1; no game launched)", fill=(220, 220, 220))
comp2.paste(t0.convert("RGB"), (0, H + 48))
comp2.save(OUT / "menu-bgonly-vs-reference-2112.png")
(OUT / "render-metrics-bgonly.json").write_text(json.dumps({"times": times, "diffs": diffs, "peak": peak}, indent=1))
print("saved")
