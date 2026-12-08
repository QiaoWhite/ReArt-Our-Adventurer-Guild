"""Build per-sprite dialogue frames from a measured lip anchor (CPU only).

与 tools/anime_mouth_frames.py 的区别 (旧脚本原样保留):
  1. 嘴不再画在裁切画布的固定比例 (0.50w/0.135h) 上, 而是用 mouth_anchor.py
     在母版上测出的真实唇心/唇宽;
  2. 不做 clean_bottom_shadow —— 那是和 matte_keyed:near_white 同类的
     "贴着底边的白色就删" 规则, 会误删白靴 (由 matte_v2 在遮罩阶段处理);
  3. 每组只用一张母版, 且验证同组帧两两差异 100% 落在唇框内 (差分验收).
用法:
    python tools/anime_mouth_frames_v2.py --art-dir F:/dsh-tmp/anime-fix-art \
        --output F:/dsh-tmp/anime-frames-fix --anchors F:/dsh-tmp/anime-fix-art/anchors.json \
        --characters Eden,Luana,Barret,Yu
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from anime_mouth_frames import draw_mouth  # 复用旧的嘴形绘制, 不改动旧脚本

ALIASES = {"Fiola": {"Custom01": "Custom", "StandardSprite": "Normal"}}


def art_for_group(role_dir, role, group):
    alias = ALIASES.get(role, {}).get(group, group)
    for name in (alias, group):
        candidate = role_dir / (name + ".png")
        if candidate.is_file():
            return candidate
    return None


def phases_for(count):
    if count <= 1:
        return [0]
    if count <= 4:
        return [min(3, round(index * 3 / (count - 1))) for index in range(count)]
    return [index % 4 for index in range(count)]


def lipbox_px(anchor, expand=2):
    return (anchor["cx"] - anchor["half_w"] - expand, anchor["cy"] - anchor["half_h"] - expand,
            anchor["cx"] + anchor["half_w"] + expand, anchor["cy"] + anchor["half_h"] + expand)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--art-dir", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--anchors", required=True)
    parser.add_argument("--atlas-exports", default=None)
    parser.add_argument("--characters", required=True)
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    exports = Path(args.atlas_exports) if args.atlas_exports else repo / "ArtSources/NPC-Groups"
    art_root = Path(args.art_dir)
    output = Path(args.output)
    anchors = json.loads(Path(args.anchors).read_text(encoding="utf-8"))
    plan = {}
    validation = {}
    for character in [c.strip() for c in args.characters.split(",") if c.strip()]:
        meta = json.loads((exports / character / "character.json").read_text(encoding="utf-8-sig"))
        files = {}
        missing = []
        role_dir = art_root / character
        for group, sprites in meta["groups"].items():
            path = art_for_group(role_dir, character, group)
            if path is None:
                missing.append(group)
                continue
            key = character + "/" + path.stem
            anchor = anchors.get(key)
            if anchor is None:
                raise SystemExit("缺少口型锚点: " + key)
            art = Image.open(path).convert("RGBA")
            box = art.getchannel("A").getbbox()
            if box:
                art = art.crop(box)
                anchor = dict(anchor)
                anchor.update({"cx": anchor["cx"] - box[0], "cy": anchor["cy"] - box[1]})
                if anchor.get("face_box"):
                    fb = anchor["face_box"]
                    anchor["face_box"] = [fb[0] - box[0], fb[1] - box[1], fb[2] - box[0], fb[3] - box[1]]
            phases = phases_for(len(sprites))
            frames = []
            for index, sprite in enumerate(sprites):
                variant = 1 if (len(sprites) > 4 and index >= 4) else 0
                frame = draw_mouth(art, (anchor["cx"], anchor["cy"]), phases[index],
                                   anchor["half_w"] * 2, variant)
                frames.append((sprite, frame))
            # 差分验收: 两两差异必须落在唇框内
            lb = lipbox_px(anchor)
            outside = 0
            diff_bbox = None
            arrays = [np.array(f).astype(np.int16) for _s, f in frames]
            xs, ys = [], []
            for i in range(len(arrays)):
                for j in range(i + 1, len(arrays)):
                    d = np.abs(arrays[i][:, :, :3] - arrays[j][:, :, :3]).max(axis=2) > 2
                    if not d.any():
                        continue
                    yy, xx = np.nonzero(d)
                    xs += [int(xx.min()), int(xx.max())]
                    ys += [int(yy.min()), int(yy.max())]
                    mask_out = np.ones_like(d)
                    mask_out[max(0, lb[1]):lb[3], max(0, lb[0]):lb[2]] = False
                    outside += int((d & mask_out).sum())
            if xs:
                diff_bbox = [min(xs), min(ys), max(xs) + 1, max(ys) + 1]
            digests = {f.tobytes() for _s, f in frames}
            validation[character + "/" + group] = {
                "sprites": len(sprites), "unique": len(digests) == len(frames),
                "diff_bbox": diff_bbox, "lip_box": list(lb),
                "outside_lipbox_px": outside, "anchor_confidence": anchor["confidence"],
            }
            for sprite, frame in frames:
                target = output / character / (sprite + ".png")
                target.parent.mkdir(parents=True, exist_ok=True)
                frame.save(target)
                files[sprite] = target.relative_to(output).as_posix()
        plan[character] = {"atlas": meta["atlas"], "frames": files, "groups": meta["groups"]}
        print(character, len(files), "frames", ("missing " + ",".join(missing)) if missing else "", flush=True)
    output.mkdir(parents=True, exist_ok=True)
    (output / "frame-plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    (output / "frame-validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=1),
                                                  encoding="utf-8")
    bad = {k: v for k, v in validation.items() if v["outside_lipbox_px"] or not v["unique"]}
    print("groups", len(validation), "outside-lipbox/duplicate groups:", len(bad))
    for k, v in bad.items():
        print("  BAD", k, v)


if __name__ == "__main__":
    main()
