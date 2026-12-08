"""Build per-sprite dialogue frames from anime art with synthesized mouth phases.

char_build rejects groups whose sprites share identical pixels, so each sprite
gets its own mouth phase.  The face is located with a skin-colour heuristic and
a small anime-style mouth is drawn for phases 1-3.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ALIASES = {"Fiola": {"Custom01": "Custom", "StandardSprite": "Normal"}}


def clean_bottom_shadow(art):
    arr = np.array(art).astype(np.int16)
    height = arr.shape[0]
    band = arr[int(height * 0.80):, :, :3].astype(np.int16)
    near_white = (band.min(axis=2) > 222) & ((band.max(axis=2) - band.min(axis=2)) < 28)
    from scipy import ndimage
    labels, count = ndimage.label(near_white.astype(np.uint8))
    if not count:
        return art
    border = set(labels[-1, :].tolist()) | set(labels[:, -1].tolist()) | set(labels[:, 0].tolist())
    mask = np.isin(labels, [l for l in border if l])
    if not mask.any():
        return art
    out = np.array(art)
    out[int(height * 0.80):, :, 3][mask] = 0
    return Image.fromarray(out)


def face_box(art):
    arr = np.array(art.convert("RGB")).astype(np.int16)
    height, width = arr.shape[:2]
    top = arr[: int(height * 0.42)]
    r, g, b = top[:, :, 0], top[:, :, 1], top[:, :, 2]
    alpha = np.array(art.getchannel("A"))[: int(height * 0.42)]
    skin = (r > 150) & (g > 95) & (b > 70) & (r > g + 12) & (g > b - 5) & (alpha > 128)
    from scipy import ndimage
    labels, count = ndimage.label(skin.astype(np.uint8))
    if not count:
        return None
    sizes = ndimage.sum(skin, labels, range(1, count + 1))
    index = int(np.argmax(sizes)) + 1
    ys, xs = np.where(labels == index)
    if len(xs) < 200:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def draw_mouth(art, point, phase, face_w, variant=0):
    image = art.copy()
    x, y = point
    radius_x = max(3.0, face_w * 0.045) * (1.12 if variant else 1.0)
    radius_y = max(1.5, face_w * 0.018) * (1.15 if variant else 1.0)
    if variant:
        x += int(face_w * 0.02)
    shape = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(shape)
    if phase == 0:
        draw.line([(x - radius_x, y), (x + radius_x, y)], fill=(70, 35, 40, 210),
                  width=max(1, round(face_w * 0.006)))
    else:
        half_w = radius_x * (0.6 + 0.15 * phase)
        half_h = radius_y * (0.5 + 0.55 * phase)
        draw.ellipse([x - half_w, y - half_h, x + half_w, y + half_h],
                     fill=(88, 45, 50, 225))
        if phase >= 2:
            draw.ellipse([x - half_w * 0.45, y + half_h * 0.25,
                          x + half_w * 0.45, y + half_h * 0.9], fill=(190, 105, 105, 200))
    shape = shape.filter(ImageFilter.GaussianBlur(max(0.4, face_w * 0.006)))
    image.alpha_composite(shape)
    return image


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--art-dir", default="F:/dsh-tmp/npc-art/anime-2k")
    parser.add_argument("--atlas-exports", default=None)
    parser.add_argument("--output", required=True)
    parser.add_argument("--characters", default="Fiola")
    parser.add_argument("--mouth-x-frac", type=float, default=0.50)
    parser.add_argument("--mouth-y-frac", type=float, default=0.135)
    parser.add_argument("--face-w-frac", type=float, default=0.16)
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
            names = [art_name, emotion]
            path = None
            for name in names:
                for candidate in (art_dir / character / (name + "-00-doubao_2k.png"),
                                  art_dir / character / (name + "_2k.png")):
                    if candidate.is_file():
                        path = candidate
                        break
                if path:
                    break
            if path is None:
                missing.append(emotion)
                continue
            art = clean_bottom_shadow(Image.open(path).convert("RGBA"))
            box = art.getchannel("A").getbbox()
            if box:
                art = art.crop(box)
            # Full-body dialogue art keeps the head near the top centre; the
            # skin-colour heuristic also picks up arms, so use fixed fractions.
            fallback = (int(art.width * args.mouth_x_frac), int(art.height * args.mouth_y_frac))
            fw = max(1, int(art.width * args.face_w_frac))
            count = len(sprites)
            phases = []
            for index in range(count):
                if count <= 4:
                    phases.append(0 if count < 2 else min(3, round(index * 3 / (count - 1))))
                else:
                    phases.append(index % 4)
            offsets = [0, max(1, int(art.height * 0.006)), -max(1, int(art.height * 0.006)),
                       max(2, int(art.height * 0.012))]
            frames = {}
            for offset in offsets:
                frames = {}
                digests = set()
                unique = True
                for index, sprite in enumerate(sprites):
                    point = (fallback[0], fallback[1] + offset)
                    variant = 1 if (count > 4 and index >= 4) else 0
                    frame = draw_mouth(art, point, phases[index], fw, variant)
                    digest = frame.tobytes()
                    if digest in digests:
                        unique = False
                        break
                    digests.add(digest)
                    frames[sprite] = frame
                if unique:
                    break
            for sprite, frame in frames.items():
                target = output / character / (sprite + ".png")
                target.parent.mkdir(parents=True, exist_ok=True)
                frame.save(target)
                files[sprite] = target.relative_to(output).as_posix()
        plan[character] = {"atlas": meta["atlas"], "frames": files, "groups": meta["groups"]}
        print(character, len(files), "frames", ("missing " + ",".join(missing)) if missing else "")
    output.mkdir(parents=True, exist_ok=True)
    (output / "frame-plan.json").write_text(json.dumps(plan, indent=2))
    print("frame plan ->", output / "frame-plan.json")


if __name__ == "__main__":
    main()