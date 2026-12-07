"""Pick the better of two anime variants per emotion group.

The two batches differ in how wide the figure is: the narrow-pose (v2) batch is
usually better, but some groups came out wider than before.  For each group we
estimate the on-screen height ratio  min(1, tile_aspect / art_aspect)  from the
character's tile size range and keep the variant that renders tallest.
"""
import argparse
import json
import shutil
from pathlib import Path

from PIL import Image

ALIASES = {"Fiola": {"Custom01": "Custom", "StandardSprite": "Normal"}}


def content_size(path):
    image = Image.open(path).convert("RGBA")
    box = image.getchannel("A").getbbox()
    if box:
        image = image.crop(box)
    return image.size


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dirs", nargs="+", required=True)
    parser.add_argument("--atlas-exports", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--characters", required=True)
    args = parser.parse_args()
    exports = Path(args.atlas_exports)
    output = Path(args.output)
    report = []
    for character in [c.strip() for c in args.characters.split(",") if c.strip()]:
        meta = json.loads((exports / character / "character.json").read_text(encoding="utf-8-sig"))
        width = sum(meta["size_range"]["width"]) / len(meta["size_range"]["width"])
        height = sum(meta["size_range"]["height"]) / len(meta["size_range"]["height"])
        tile_aspect = width / height
        aliases = ALIASES.get(character, {})
        for emotion in meta["groups"]:
            name = aliases.get(emotion, emotion)
            best = None
            for directory in args.dirs:
                candidates = [Path(directory) / character / (name + "-00-doubao.png"),
                              Path(directory) / character / (name + ".png")]
                if emotion != name:
                    candidates += [Path(directory) / character / (emotion + "-00-doubao.png"),
                                   Path(directory) / character / (emotion + ".png")]
                for candidate in candidates:
                    if candidate.is_file():
                        w, h = content_size(candidate)
                        ratio = min(1.0, tile_aspect / (w / h))
                        if best is None or ratio > best[0]:
                            best = (ratio, candidate, w, h)
                        break
            if best is None:
                print("MISSING", character, emotion)
                continue
            target = output / character / (name + "-00-doubao.png")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(best[1], target)
            report.append({"character": character, "group": emotion, "file": str(best[1]),
                           "size": [best[2], best[3]], "height_ratio": round(best[0], 3)})
    (output / "selection.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    for item in report:
        print(item["character"], item["group"], item["size"], "h_ratio", item["height_ratio"])
    print("mean h_ratio", round(sum(i["height_ratio"] for i in report) / len(report), 3))


if __name__ == "__main__":
    main()