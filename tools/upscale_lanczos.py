"""Upscale matted anime art with Lanczos + unsharp (CPU, no GPU/OOM risk)."""
import argparse
from pathlib import Path

from PIL import Image, ImageFilter


def upscale(path, target_height, out_dir):
    image = Image.open(path).convert("RGBA")
    box = image.getchannel("A").getbbox()
    if box:
        image = image.crop(box)
    width, height = image.size
    if height >= target_height:
        target = image
    else:
        scale = target_height / height
        size = (max(1, round(width * scale)), target_height)
        rgb = image.convert("RGB").resize(size, Image.Resampling.LANCZOS)
        rgb = rgb.filter(ImageFilter.UnsharpMask(radius=1.4, percent=90, threshold=2))
        alpha = image.getchannel("A").resize(size, Image.Resampling.LANCZOS)
        target = rgb.convert("RGBA")
        target.putalpha(alpha)
    out_dir.mkdir(parents=True, exist_ok=True)
    result = out_dir / path.parent.name / (Path(path).stem + "_2k.png")
    result.parent.mkdir(parents=True, exist_ok=True)
    target.save(result)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--target-height", type=int, default=2030)
    args = parser.parse_args()
    source = Path(args.input)
    files = [source] if source.is_file() else sorted(source.rglob("*.png"))
    out_dir = Path(args.output)
    done = 0
    for path in files:
        if path.stem.endswith("_2k"):
            continue
        result = upscale(path, args.target_height, out_dir)
        done += 1
        print(path.name, "->", result.name, Image.open(result).size, flush=True)
    print("upscaled", done, "files ->", out_dir)


if __name__ == "__main__":
    main()