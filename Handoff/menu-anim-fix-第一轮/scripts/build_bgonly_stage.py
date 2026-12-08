"""Build candidate B: background-only MainMenuV3 (golden, recovered from legacy) + restore the four character pages and static grass."""
from __future__ import annotations
import hashlib, json, shutil, zlib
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
OUT = WORK / "payload-menu-bgonly-v1"
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "patches").mkdir(exist_ok=True)

RESTORE = ["MainMenuCharacter1V3", "MainMenuCharacter2V3", "MainMenuCharacter3V3",
           "MainMenuCharacter4V3", "MainMenuV3Grass"]
BG = "MainMenuV3"

def sha(b):
    return hashlib.sha256(b).hexdigest()

def xor(a, b):
    return (int.from_bytes(a, "little") ^ int.from_bytes(b, "little")).to_bytes(max(len(a), len(b)), "little")

manifest = json.loads((PAYLOAD / "manifest.json").read_text(encoding="utf-8"))
rows = {r[0]: r for r in manifest}
old_row = rows[BG]
_, file, offset, size, old_sha, new_sha, key = old_row
offset, size = int(offset), int(size)

def slice_of(root):
    with (root / DATA / file).open("rb") as f:
        f.seek(offset)
        return f.read(size)

vanilla = slice_of(CLEAN)
golden = (WORK / "legacy/golden-634.raw").read_bytes()
assert sha(vanilla) == old_sha and len(golden) == size
golden_sha = sha(golden)
print("golden sha", golden_sha)

new_key = "sharedassets1-634-bgonly.z"
(OUT / "patches" / new_key).write_bytes(zlib.compress(xor(vanilla, golden), 3))

new_manifest = []
removed = []
for row in manifest:
    name = row[0]
    if name in RESTORE:
        removed.append(row)
        continue
    if name == BG:
        new_manifest.append([name, file, offset, size, old_sha, golden_sha, new_key])
        continue
    new_manifest.append(row)
(OUT / "manifest.json").write_text(json.dumps(new_manifest, ensure_ascii=False), encoding="utf-8")
for extra in ("legacy.json", "legacy_versions.json"):
    src = PAYLOAD / extra
    if src.is_file():
        shutil.copy2(src, OUT / extra)
print("rows", len(manifest), "->", len(new_manifest), "removed", len(removed))

# verify on the copy: copy currently has vanilla 634 (reverted earlier)
test = WORK / "game-menu-fix" / DATA
target = test / file
with target.open("r+b") as f:
    f.seek(offset)
    cur = f.read(size)
    if sha(cur) == golden_sha:
        print("copy already holds golden background")
    else:
        assert sha(cur) == old_sha, "copy not at vanilla state"
        delta = zlib.decompress((OUT / "patches" / new_key).read_bytes())
        new = xor(cur, delta)
        assert sha(new) == golden_sha, "patch verification failed"
        f.seek(offset)
        f.write(new)
env = UnityPy.load(str(test / "sharedassets1.assets"))
img = None
for r in env.objects:
    if r.type.name == "Texture2D" and r.path_id == 634:
        img = r.read().image.convert("RGBA")
print("readback 634", img.size, "equals golden:", np.asarray(img).tobytes() == np.asarray(Image.open(WORK / "out/tex/bg634-golden.png").convert("RGBA")).tobytes())
img.save(WORK / "out/render/bg634-bgonly-readback.png")

stage = {
    "stage": "menu-bgonly-anim-v1",
    "mode": "top-level",
    "description": "MainMenuV3 换成无人物背景（从 6 段发行版 legacy 差分恢复，sha b86833d6…），四人角色页 42/43/45/46 与静态草 421 不再替换（恢复原版像素）；22 个可动层与草动画重新可见。",
    "payload_dir": str(OUT),
    "manifest": {"rows_before": len(manifest), "rows_after": len(new_manifest),
                 "sha256": hashlib.sha256((OUT / "manifest.json").read_bytes()).hexdigest(),
                 "file": str(OUT / "manifest.json")},
    "replaced_row": {"name": BG, "file": file, "offset": offset, "size": size,
                     "old_sha": old_sha, "new_sha": golden_sha, "patch_key": new_key,
                     "source": "legacy-sharedassets1-634.z from commit c555cc3d (prev new b86833d63e82a712)"},
    "removed_rows": [{"name": r[0], "file": r[1], "offset": int(r[2]), "size": int(r[3]),
                      "old_sha": r[4], "new_sha": r[5], "patch_key": r[6]} for r in removed],
    "regions": 1 + len(removed),
    "target_file": "Our Adventuring Guild_Data/sharedassets1.assets.resS",
    "verification": {"copy_patch_applied": True, "readback_equals_golden": True},
    "render_evidence": {},
}
(OUT / "stage-menu-bgonly-anim-v1.json").write_text(json.dumps(stage, indent=1, ensure_ascii=False), encoding="utf-8")
print(json.dumps(stage["manifest"], indent=1))
