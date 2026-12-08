"""Render before/after menu frames and motion evidence (CPU only, no game)."""
from __future__ import annotations
import json, time
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageChops
import render_menu as R

W, H = 1282, 721
CLEAN = r"F:/dsh-tmp/guild-clean"
INST = r"F:/Program Files/Steam/steamapps/common/Our Adventurer Guild"
OUT = Path(r"F:/dsh-tmp/menu-anim-fix/out/render")
OUT.mkdir(parents=True, exist_ok=True)

def load(game_root):
    env, scene = R.load_scene(game_root)
    units = R.build_units(env, scene)
    bg = R.background(game_root, env, W, H)
    return env, units, bg

t0 = time.time()
env_c, units_c, bg_c = load(CLEAN)
print("clean loaded %.1fs" % (time.time()-t0))
env_i, units_i, bg_i = load(INST)
print("installed loaded %.1fs" % (time.time()-t0))
cache_clean = {}
cache_inst = {}

def render(units, env, t, bg, cache):
    return R.render_units(units, env, W, H, t, supersample=2, bg=bg, page_cache=cache)

# before (current install: empty character pages, flattened key art)
before = render(units_i, env_i, 0.0, bg_i, cache_inst)
before.convert("RGB").save(OUT / "menu-before-current.png")
# after bind pose
after0 = render(units_c, env_c, 0.0, bg_c, cache_clean)
after0.convert("RGB").save(OUT / "menu-after-bindpose-t0.png")

# animation sweep
times = [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5]
frames = {}
diffs = {}
a0 = np.asarray(after0.convert("RGB"), dtype=np.int16)
for t in times:
    img = render(units_c, env_c, t, bg_c, cache_clean)
    img.convert("RGB").save(OUT / ("menu-after-t%.1f.png" % t))
    a = np.asarray(img.convert("RGB"), dtype=np.int16)
    d = np.abs(a - a0).sum(axis=2)
    frames[t] = img
    diffs[t] = {"changed_px_gt12": int((d > 12).sum()), "max_abs_sum": int(d.max()), "mean": round(float(d.mean()), 3)}
    print("t=%.1f changed=%d mean=%.2f" % (t, diffs[t]["changed_px_gt12"], diffs[t]["mean"]))

peak = max(diffs, key=lambda k: diffs[k]["changed_px_gt12"])
print("peak", peak)
peak_img = frames[peak]
peak_img.convert("RGB").save(OUT / "menu-after-anim-peak.png")
# heat map of changed area (t=0 vs peak)
ap = np.asarray(peak_img.convert("RGB"), dtype=np.int16)
d = np.abs(ap - a0).sum(axis=2)
heat = np.zeros((H, W, 4), dtype=np.uint8)
mask = d > 12
heat[mask] = [255, 40, 40, 255]
heat_img = Image.fromarray(heat, "RGBA")
overlay = Image.alpha_composite(after0.convert("RGBA"), heat_img)
overlay.convert("RGB").save(OUT / "menu-after-motion-heatmap.png")

# motion strip: t=0 + selected times, cropped to character area
strip_times = [0.0] + times
thumbs = []
for t in strip_times:
    im = after0 if t == 0.0 else frames[t]
    thumbs.append(im.convert("RGB").resize((W // 2, H // 2), Image.LANCZOS))
cols = 4
rows = (len(thumbs) + cols - 1) // cols
tw, th = W // 2, H // 2
sheet = Image.new("RGB", (cols * tw, rows * (th + 18)), (18, 18, 22))
dr = ImageDraw.Draw(sheet)
for i, (t, im) in enumerate(zip(strip_times, thumbs)):
    x = (i % cols) * tw; y = (i // cols) * (th + 18)
    sheet.paste(im, (x, y + 18))
    dr.text((x + 6, y + 3), "after  t=%.1fs" % t, fill=(240, 240, 240))
sheet.save(OUT / "menu-after-motion-strip.png")

# before/after comparison sheet
ba = Image.new("RGB", (W, 2 * (H // 2) + 40), (18, 18, 22))
d2 = ImageDraw.Draw(ba)
ba.paste(before.convert("RGB").resize((W // 2, H // 2), Image.LANCZOS), (W // 4, 4))
ba.paste(after0.convert("RGB").resize((W // 2, H // 2), Image.LANCZOS), (W // 4, H // 2 + 24))
d2.text((10, 6), "BEFORE (current install): pages 42/43/45/46 alpha=0, flattened key art", fill=(255, 200, 200))
d2.text((10, H // 2 + 26), "AFTER (candidate): original 22 layers + grass restored, t=0 bind pose", fill=(200, 255, 200))
ba.save(OUT / "menu-before-after.png")

# quantitative: bone angle deltas
report = {"times": times, "diffs": diffs, "peak": peak}
# per-unit motion
for unit in units_c:
    world0, _ = R.pose_world(unit, 0.0)
    worldp, _ = R.pose_world(unit, peak)
    total = 0.0
    maxd = 0.0
    for path in world0:
        if path in worldp:
            dp = worldp[path][:3, 3] - world0[path][:3, 3]
            n = float(np.linalg.norm(dp))
            total += n
            maxd = max(maxd, n)
    report.setdefault("units", {})[unit.name] = {"sum_bone_translation_delta": round(total, 3),
                                                "max_bone_translation_delta": round(maxd, 3)}
print(json.dumps(report, indent=1, ensure_ascii=False))
(OUT / "render-metrics.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
print("done %.1fs" % (time.time()-t0))
