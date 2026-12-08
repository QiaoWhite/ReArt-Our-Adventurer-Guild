"""Recover the earlier background-only MainMenuV3 (golden) from the legacy delta."""
import hashlib, json, zlib
from pathlib import Path
import numpy as np
from PIL import Image
import UnityPy

CLEAN = Path(r"F:/dsh-tmp/guild-clean")
INST = Path(r"F:/Program Files/Steam/steamapps/common/Our Adventurer Guild")
DATA = "Our Adventuring Guild_Data"
WORK = Path(r"F:/dsh-tmp/menu-anim-fix")
legacy = WORK / "legacy/legacy-sharedassets1-634.z"

row = None
manifest = json.loads((INST / "GuildRepaint/tools/payload/manifest.json").read_text(encoding="utf-8"))
for r in manifest:
    if r[0] == "MainMenuV3":
        row = r
        break
name, file, offset, size, old_sha, new_sha, key = row
offset, size = int(offset), int(size)
print("row", name, file, offset, size, "old", old_sha[:12], "new", new_sha[:12], key)

def read_slice(root):
    with (root / DATA / file).open("rb") as f:
        f.seek(offset)
        return f.read(size)

vanilla = read_slice(CLEAN)
keyart = read_slice(INST)
assert hashlib.sha256(vanilla).hexdigest() == old_sha
assert hashlib.sha256(keyart).hexdigest() == new_sha
delta = zlib.decompress(legacy.read_bytes())
print("legacy delta len", len(delta))
golden = bytes(int.from_bytes(vanilla, "little") ^ int.from_bytes(delta, "little") for _ in [0]).to_bytes(size, "little") if False else (int.from_bytes(vanilla, "little") ^ int.from_bytes(delta, "little")).to_bytes(len(vanilla), "little")
print("golden sha", hashlib.sha256(golden).hexdigest()[:16])
# decode golden by writing into the test copy's 634 slice
test = WORK / "game-menu-fix" / DATA
target = test / file
with target.open("r+b") as f:
    f.seek(offset)
    f.write(golden)
env = UnityPy.load(str(test / "sharedassets1.assets"))
img = None
for r in env.objects:
    if r.type.name == "Texture2D" and r.path_id == 634:
        img = r.read().image.convert("RGBA")
        break
print("decoded", img.size)
img.save(WORK / "out/tex/bg634-golden.png")
arr = np.asarray(img.convert("RGB"), dtype=np.int16)
print("golden mean rgb", arr.reshape(-1, 3).mean(axis=0).round(1))
# also save raw bytes for stage build
(WORK / "legacy/golden-634.raw").write_bytes(golden)
print("saved golden raw")
