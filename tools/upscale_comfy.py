"""Upscale anime dialogue art with ComfyUI's Real-ESRGAN anime model.

ComfyUI's upscale nodes work on RGB only, so the alpha channel is rescaled with
Pillow (LANCZOS) and re-composited after the model has upscaled the colour art.
"""
import argparse
import json
import shutil
import time
import uuid
from pathlib import Path

import urllib.request
from PIL import Image

COMFY = "http://127.0.0.1:8188"
COMFY_DIR = Path("F:/dsh-tmp/ComfyUI")
MODEL = "RealESRGAN_x4plus_anime_6B.pth"


def post_json(url, payload, timeout=30):
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data,
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def get_json(url, timeout=30):
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def workflow_for(filename, target_w, target_h, prefix):
    return {
        "1": {"class_type": "LoadImage", "inputs": {"image": filename}},
        "2": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": MODEL}},
        "3": {"class_type": "ImageUpscaleWithModel",
              "inputs": {"upscale_model": ["2", 0], "image": ["1", 0]}},
        "4": {"class_type": "ImageScale",
              "inputs": {"image": ["3", 0], "upscale_method": "lanczos",
                         "width": target_w, "height": target_h, "crop": "disabled"}},
        "5": {"class_type": "SaveImage",
              "inputs": {"images": ["4", 0], "filename_prefix": prefix}},
    }


def run_upscale(source, target_height, out_dir, timeout=600, poll=2.0):
    image = Image.open(source).convert("RGBA")
    box = image.getchannel("A").getbbox()
    if box:
        image = image.crop(box)
    width, height = image.size
    target_h = target_height
    target_w = max(1, round(width * target_h / height))
    # ComfyUI rejects odd/big sizes poorly; keep it even.
    target_w -= target_w % 2
    target_h -= target_h % 2
    token = uuid.uuid4().hex[:10]
    input_name = "upscale_%s.png" % token
    input_path = COMFY_DIR / "input" / input_name
    input_path.parent.mkdir(parents=True, exist_ok=True)
    image.convert("RGB").save(input_path)
    prefix = "guildrepaint_upscale_%s" % token
    prompt_id = str(uuid.uuid4())
    post_json(COMFY + "/prompt", {"prompt": workflow_for(input_name, target_w, target_h, prefix),
                                  "client_id": prompt_id})
    deadline = time.time() + timeout
    outputs = None
    while time.time() < deadline:
        time.sleep(poll)
        history = get_json(COMFY + "/history/" + prompt_id)
        if prompt_id in history:
            outputs = history[prompt_id].get("outputs", {})
            break
    if not outputs:
        raise TimeoutError("upscale timed out for " + str(source))
    files = []
    for node in outputs.values():
        for item in node.get("images", []):
            files.append(item)
    if not files:
        raise RuntimeError("upscale produced no image for " + str(source))
    produced = COMFY_DIR / "output" / files[0].get("subfolder", "") / files[0]["filename"]
    result = Image.open(produced).convert("RGB")
    if result.size != (target_w, target_h):
        result = result.resize((target_w, target_h), Image.Resampling.LANCZOS)
    alpha = image.getchannel("A").resize((target_w, target_h), Image.Resampling.LANCZOS)
    result = result.convert("RGBA")
    result.putalpha(alpha)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / (Path(source).stem + "_2k.png")
    result.save(target)
    input_path.unlink(missing_ok=True)
    try:
        produced.unlink(missing_ok=True)
    except OSError:
        pass
    return target


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, help="file or directory")
    parser.add_argument("--output", required=True)
    parser.add_argument("--target-height", type=int, default=2030)
    parser.add_argument("--timeout", type=int, default=900)
    args = parser.parse_args()
    source = Path(args.input)
    files = [source] if source.is_file() else sorted(source.rglob("*.png"))
    out_dir = Path(args.output)
    done = 0
    for path in files:
        if path.stem.endswith("_2k"):
            continue
        started = time.time()
        target = run_upscale(path, args.target_height, out_dir, timeout=args.timeout)
        done += 1
        print("%s -> %s (%.1fs)" % (path.name, target.name, time.time() - started), flush=True)
    print("upscaled", done, "files ->", out_dir)


if __name__ == "__main__":
    main()
