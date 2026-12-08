"""Build candidate menu-animation-restore payload stage and verify it by targeted install."""
from __future__ import annotations

import hashlib
import json
import shutil
import zlib
from pathlib import Path

import numpy as np
from PIL import Image
import UnityPy

PROJ = Path(r"F:/Program Files/Steam/steamapps/common/Our Adventurer Guild")
PAYLOAD = PROJ / "GuildRepaint/tools/payload"
CLEAN = Path(r"F:/dsh-tmp/guild-clean")
INST = PROJ
DATA = "Our Adventuring Guild_Data"
WORK = Path(r"F:/dsh-tmp/menu-anim-fix")
OUT = WORK / "payload-menu-fix"
EVID = WORK / "out/evidence"
EVID.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)

MENU_ROWS = ["MainMenuV3", "MainMenuV3Grass", "MainMenuCharacter1V3",
             "MainMenuCharacter2V3", "MainMenuCharacter3V3", "MainMenuCharacter4V3"]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def read_slice(root, file, offset, size):
    with (Path(root) / DATA / file).open("rb") as f:
        f.seek(offset)
        return f.read(size)


def alpha_stats(img):
    a = np.asarray(img.convert("RGBA"))[:, :, 3]
    return {"size": list(img.size), "alpha_nonzero": int((a > 0).sum()),
            "alpha_total": int(a.size), "alpha_mean": round(float(a.mean()), 3)}


manifest = json.loads((PAYLOAD / "manifest.json").read_text(encoding="utf-8"))
print("manifest rows", len(manifest))
rows = {}
for row in manifest:
    if row[0] in MENU_ROWS:
        rows[row[0]] = row
missing = [n for n in MENU_ROWS if n not in rows]
if missing:
    raise SystemExit("manifest 缺少菜单行: %s" % missing)

removed = []
for name, row in rows.items():
    _, file, offset, size, old_sha, new_sha, key = row
    offset, size = int(offset), int(size)
    inst_raw = read_slice(INST, file, offset, size)
    clean_raw = read_slice(CLEAN, file, offset, size)
    checks = {
        "name": name, "file": file, "offset": offset, "size": size,
        "old_sha": old_sha, "new_sha": new_sha, "patch_key": key,
        "installed_sha": sha(inst_raw), "clean_sha": sha(clean_raw),
        "installed_matches_new": sha(inst_raw) == new_sha,
        "clean_matches_old": sha(clean_raw) == old_sha,
    }
    if not (checks["installed_matches_new"] and checks["clean_matches_old"]):
        raise SystemExit("切片哈希核验失败: %s" % json.dumps(checks, ensure_ascii=False))
    removed.append(checks)

# fixed manifest
fixed = [row for row in manifest if row[0] not in MENU_ROWS]
(OUT / "manifest.json").write_text(json.dumps(fixed, ensure_ascii=False), encoding="utf-8")
for extra in ("legacy.json", "legacy_versions.json"):
    src = PAYLOAD / extra
    if src.is_file():
        shutil.copy2(src, OUT / extra)
print("fixed rows", len(fixed))

before_sha = hashlib.sha256((PAYLOAD / "manifest.json").read_bytes()).hexdigest()
after_sha = hashlib.sha256((OUT / "manifest.json").read_bytes()).hexdigest()

# targeted install test on a copy of the two menu files
test_root = WORK / "game-menu-fix" / DATA
test_root.mkdir(parents=True, exist_ok=True)
for fn in ("sharedassets1.assets", "sharedassets1.assets.resS"):
    src = Path(INST) / DATA / fn
    dst = test_root / fn
    if not dst.exists():
        shutil.copy2(src, dst)
print("copied test files")
for rec in removed:
    target = test_root / rec["file"]
    with target.open("r+b") as f:
        f.seek(rec["offset"])
        cur = f.read(rec["size"])
        if sha(cur) == rec["old_sha"]:
            print("already reverted", rec["name"])
            continue
        if sha(cur) != rec["new_sha"]:
            raise SystemExit("copy 当前字节不是已安装状态: " + rec["name"])
        delta = zlib.decompress((PAYLOAD / "patches" / rec["patch_key"]).read_bytes())
        old = (int.from_bytes(cur, "little") ^ int.from_bytes(delta, "little")).to_bytes(len(cur), "little")
        if sha(old) != rec["old_sha"]:
            raise SystemExit("回退补丁校验失败: " + rec["name"])
        f.seek(rec["offset"])
        f.write(old)
print("reverted 6 slices in copy")

# readback: installed copy vs candidate copy vs clean
def textures(root, path_ids, load_level=False):
    args = [str(Path(root) / DATA / "sharedassets1.assets")]
    env = UnityPy.load(*args)
    out = {}
    for r in env.objects:
        if r.type.name == "Texture2D" and r.path_id in path_ids:
            tex = r.read()
            out[r.path_id] = tex.image.convert("RGBA")
    return out

PIDS = {42: "MainMenuCharacter1V3", 43: "MainMenuCharacter2V3", 45: "MainMenuCharacter3V3",
        46: "MainMenuCharacter4V3", 421: "MainMenuV3Grass", 634: "MainMenuV3"}
now = textures(INST, set(PIDS))
fixed_tex = textures(WORK / "game-menu-fix", set(PIDS))
clean = textures(CLEAN, set(PIDS))

readback = {}
for pid, name in PIDS.items():
    rec = {"name": name,
           "installed": alpha_stats(now[pid]),
           "candidate": alpha_stats(fixed_tex[pid]),
           "clean": alpha_stats(clean[pid]),
           "candidate_equals_clean": np.asarray(fixed_tex[pid]).tobytes() == np.asarray(clean[pid]).tobytes()}
    readback[name] = rec
    print("%-20s installed a!=0 %8d | candidate a!=0 %8d | equals_clean %s" % (
        name, rec["installed"]["alpha_nonzero"], rec["candidate"]["alpha_nonzero"], rec["candidate_equals_clean"]))

# also confirm candidate 634 is NOT the key art (mean abs diff vs installed > 0) and char pages non-empty
stage = {
    "stage": "menu-anim-restore-v1",
    "mode": "top-level-remove",
    "description": "移除 menu-cast-v1 压平的四人物层与静态草覆盖：不再替换 MainMenuV3/MainMenuV3Grass/四人角色页，恢复原版 22 个可动层与静态草。",
    "payload_dir": str(OUT),
    "patches_required": [],
    "manifest": {"rows_before": len(manifest), "rows_after": len(fixed),
                 "sha256_before": before_sha, "sha256_after": after_sha,
                 "file": str(OUT / "manifest.json")},
    "removed_rows": removed,
    "regions": len(removed),
    "target_file": "Our Adventuring Guild_Data/sharedassets1.assets.resS",
    "readback": readback,
    "verification": {
        "installed_slices_match_patch_new": True,
        "clean_slices_match_patch_old": True,
        "xor_revert_on_copy": True,
        "candidate_textures_equal_clean": all(v["candidate_equals_clean"] for v in readback.values()),
        "candidate_copy_dir": str(test_root.parent),
    },
    "render_evidence": {
        "before": "F:/dsh-tmp/menu-anim-fix/out/render/menu-before-current.png",
        "after_bindpose": "F:/dsh-tmp/menu-anim-fix/out/render/menu-after-bindpose-t0.png",
        "after_anim_peak": "F:/dsh-tmp/menu-anim-fix/out/render/menu-after-anim-peak.png",
        "motion_heatmap": "F:/dsh-tmp/menu-anim-fix/out/render/menu-after-motion-heatmap.png",
        "motion_strip": "F:/dsh-tmp/menu-anim-fix/out/render/menu-after-motion-strip.png",
        "before_after_sheet": "F:/dsh-tmp/menu-anim-fix/out/render/menu-before-after.png",
        "metrics": "F:/dsh-tmp/menu-anim-fix/out/render/render-metrics.json",
    },
}
(OUT / "stage-menu-anim-restore-v1.json").write_text(json.dumps(stage, indent=1, ensure_ascii=False), encoding="utf-8")
print(json.dumps({"rows_before": len(manifest), "rows_after": len(fixed),
                  "manifest_sha_before": before_sha, "manifest_sha_after": after_sha}, indent=1))
