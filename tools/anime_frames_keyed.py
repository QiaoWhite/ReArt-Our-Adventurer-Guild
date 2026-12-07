"""Build dialogue frames from chroma-keyed anime artworks (already RGBA).

The anime batch script (comfy_batch_gen.py) outputs transparent PNGs per emotion
group.  This tool reuses one artwork for every sprite of the group and writes a
frame plan that char_build.py can consume directly.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ALIASES = {"Fiola": {"Custom01": "Custom", "StandardSprite": "Normal"}}


def clean_bottom_shadow(art):
    """Drop near-white, low-saturation ground shadows touching the bottom edge."""
    arr = np.array(art).astype(np.int16)
    height, width = arr.shape[:2]
    bottom = arr[int(height * 0.80):, :, :3]
    rgb = bottom.astype(np.int16)
    near_white = (rgb.min(axis=2) > 222) & ((rgb.max(axis=2) - rgb.min(axis=2)) < 28)
    component = near_white.astype(np.uint8)
    from scipy import ndimage
    labels, count = ndimage.label(component)
    if not count:
        return art
    border_labels = set(labels[-1, :].tolist()) | set(labels[:, -1].tolist()) | set(labels[:, 0].tolist())
    mask = np.isin(labels, [l for l in border_labels if l])
    if not mask.any():
        return art
    out = np.array(art)
    target = out[int(height * 0.80):, :, 3]
    target[mask] = 0
    return Image.fromarray(out)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--art-dir", default="F:/dsh-tmp/npc-art/anime-matted")
    parser.add_argument("--atlas-exports", default=None)
    parser.add_argument("--output", required=True)
    parser.add_argument("--characters", default="Fiola")
    parser.add_argument("--content-height", type=int, default=0,
                        help="upscale art so its content height reaches this value")
    args = parser.parse_args()
    art_dir = Path(args.art_dir)
    repo = Path(__file__).resolve().parents[1]
    exports = Path(args.atlas_exports) if args.atlas_exports else repo / "ArtSources/NPC-Groups"
    output = Path(args.output)
    plan = {}
    for character in [c.strip() for c in args.characters.split(",") if c.strip()]:
        meta = json.loads((exports / character / "character.json").read_text(encoding="utf-8-sig"))
        aliases = ALIASES.get(character, {})
        files = {}
        missing = []
        for emotion, sprites in meta["groups"].items():
            art_name = aliases.get(emotion, emotion)
            names = [art_name]
            if emotion not in names:
                names.append(emotion)
            candidates = []
            for name in names:
                candidates.extend([art_dir / character / (name + "-00-doubao_2k.png"),
                                   art_dir / character / (name + "_2k.png"),
                                   art_dir / character / (name + "-00-doubao.png"),
                                   art_dir / character / (name + ".png")])
            path = next((p for p in candidates if p.is_file()), None)
            if path is None:
                missing.append(emotion)
                continue
            art = clean_bottom_shadow(Image.open(path).convert("RGBA"))
            box = art.getchannel("A").getbbox()
            if box:
                art = art.crop(box)
            if args.content_height and art.height < args.content_height:
                scale = args.content_height / art.height
                art = art.resize((max(1, round(art.width * scale)), args.content_height),
                                 Image.Resampling.LANCZOS)
            for sprite in sprites:
                target = output / character / (sprite + ".png")
                target.parent.mkdir(parents=True, exist_ok=True)
                art.save(target)
                files[sprite] = target.relative_to(output).as_posix()
        plan[character] = {"atlas": meta["atlas"], "frames": files, "groups": meta["groups"]}
        print(character, len(files), "frames", ("missing " + ",".join(missing)) if missing else "")
    output.mkdir(parents=True, exist_ok=True)
    (output / "frame-plan.json").write_text(json.dumps(plan, indent=2))
    print("frame plan ->", output / "frame-plan.json")


if __name__ == "__main__":
    main()