"""Turn generated anime artworks into per-frame dialogue images + a frame plan.

One artwork per emotion group is reused for every sprite of that group (static
mouth), which keeps the anime batch simple and avoids expression drift.  White
backgrounds are removed with the strict border flood used by split_sheet.
"""
import argparse
import json
from pathlib import Path

from PIL import Image
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from split_sheet import matte_white

ALIASES = {"Fiola": {"Custom01": "Custom", "StandardSprite": "Normal"}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--art-dir", default="F:/dsh-tmp/hf-gen")
    parser.add_argument("--atlas-exports", default=None)
    parser.add_argument("--output", required=True)
    parser.add_argument("--characters", default="Fiola")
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
            path = art_dir / character / (art_name + ".png")
            if not path.is_file():
                missing.append(emotion)
                continue
            matte = matte_white(Image.open(path).convert("RGBA"))
            box = matte.getchannel("A").getbbox()
            if box:
                matte = matte.crop(box)
            for sprite in sprites:
                target = output / character / (sprite + ".png")
                target.parent.mkdir(parents=True, exist_ok=True)
                matte.save(target)
                files[sprite] = target.relative_to(output).as_posix()
        plan[character] = {"atlas": meta["atlas"], "frames": files, "groups": meta["groups"]}
        print(character, len(files), "frames", ("missing " + ",".join(missing)) if missing else "")
    output.mkdir(parents=True, exist_ok=True)
    (output / "frame-plan.json").write_text(json.dumps(plan, indent=2))
    print("frame plan ->", output / "frame-plan.json")


if __name__ == "__main__":
    main()
