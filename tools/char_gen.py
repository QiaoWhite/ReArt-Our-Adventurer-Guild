"""Generate replacement dialogue artwork with a local anime diffusion model.

Two passes:
  txt2img  - one base illustration per emotion (shared seed keeps composition)
  img2img  - optional refinement of the base towards the target expression

Every image is written twice: the raw generation and an RGBA cut-out produced
by the white-background matte routine below (flood fill + edge alpha recovery).
The matte is what the atlas painter consumes.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

GENERATED = Path("F:/dsh-tmp/guildwork/generated")
SPEC = Path("F:/dsh-tmp/guildwork/spec/characters.json")


# --------------------------------------------------------------------------
# matte
# --------------------------------------------------------------------------
def matte_white(image, threshold=246, feather=26):
    """Cut a figure out of a near-white background.

    Background pixels connected to the border are flood filled; edge pixels get
    partial alpha from their luminance and colour contamination is removed.
    """
    rgb = np.asarray(image.convert("RGB"), dtype=np.float32)
    height, width = rgb.shape[:2]
    near_white = np.min(rgb, axis=2) > threshold
    # BFS from the border through near-white pixels.
    from collections import deque

    visited = np.zeros((height, width), dtype=bool)
    queue = deque()
    for x in range(width):
        for y in (0, height - 1):
            if near_white[y, x]:
                queue.append((y, x))
    for y in range(height):
        for x in (0, width - 1):
            if near_white[y, x]:
                queue.append((y, x))
    while queue:
        y, x = queue.popleft()
        if visited[y, x]:
            continue
        visited[y, x] = True
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= ny < height and 0 <= nx < width and not visited[ny, nx] and near_white[ny, nx]:
                queue.append((ny, nx))
    background = visited
    alpha = np.where(background, 0.0, 1.0).astype(np.float32)
    # Recover soft edges: near-background pixels that touch the figure.
    edge = (~background) & (np.min(rgb, axis=2) > threshold - feather)
    if edge.any():
        lum = np.min(rgb, axis=2)
        alpha[edge] = np.clip((threshold - lum[edge]) / feather, 0.0, 1.0)
    # Decontaminate white spill on semi-transparent edge pixels.
    safe = np.maximum(alpha, 0.05)[:, :, None]
    fg = (rgb - (1.0 - alpha[:, :, None]) * 255.0) / safe
    out = np.dstack([np.clip(fg, 0, 255), np.clip(alpha * 255, 0, 255)]).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def trim(image):
    box = image.getchannel("A").getbbox()
    return image.crop(box) if box else image


# --------------------------------------------------------------------------
# model
# --------------------------------------------------------------------------
def load_pipeline(model_dir, device="cuda"):
    import torch
    from diffusers import StableDiffusionPipeline
    from diffusers.schedulers import DPMSolverMultistepScheduler

    pipe = StableDiffusionPipeline.from_pretrained(
        str(model_dir),
        torch_dtype=torch.float16,
        safety_checker=None,
        requires_safety_checker=False,
    )
    pipe.scheduler = DPMSolverMultistepScheduler.from_config(
        pipe.scheduler.config, use_karras_sigmas=True, algorithm_type="dpmsolver++"
    )
    pipe = pipe.to(device)
    pipe.enable_attention_slicing()
    pipe.set_progress_bar_config(disable=True)
    return pipe


def generate(pipe, prompt, negative, width, height, seed, steps=28, guidance=7.0):
    import torch

    generator = torch.Generator(device=pipe.device).manual_seed(int(seed))
    result = pipe(
        prompt=prompt,
        negative_prompt=negative,
        width=width,
        height=height,
        num_inference_steps=steps,
        guidance_scale=guidance,
        generator=generator,
    )
    return result.images[0]


def refine(pipe, image, prompt, negative, strength, seed, steps=20, guidance=6.5):
    import torch

    generator = torch.Generator(device=pipe.device).manual_seed(int(seed))
    result = pipe(
        prompt=prompt,
        negative_prompt=negative,
        image=image,
        strength=strength,
        num_inference_steps=steps,
        guidance_scale=guidance,
        generator=generator,
    )
    return result.images[0]


# --------------------------------------------------------------------------
# sizes
# --------------------------------------------------------------------------
def generation_size(tile_w, tile_h, budget=1024):
    """Pick a diffusion-friendly size that matches the tile aspect."""
    aspect = tile_w / tile_h
    height = budget
    width = int(round(height * aspect / 64.0)) * 64
    if width > 768:
        width = 768
        height = int(round(width / aspect / 64.0)) * 64
    width = max(320, min(768, width))
    height = max(320, min(1024, height))
    return width, height


def load_characters():
    return json.loads(SPEC.read_text())


def build_prompt(spec, character, emotion):
    style = spec["_style"]
    data = spec["characters"][character]
    expression = data["emotions"].get(emotion, "")
    parts = [style["quality"], style["style"], data["prompt"], data["framing"], expression,
             style["background"]]
    prompt = ", ".join(p for p in parts if p)
    return prompt, style["negative"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--character", required=True)
    parser.add_argument("--model", default="F:/dsh-tmp/models/counterfeit-v2.5")
    parser.add_argument("--seed", type=int, default=1234)
    parser.add_argument("--steps", type=int, default=28)
    parser.add_argument("--guidance", type=float, default=7.0)
    parser.add_argument("--emotions", default=None, help="comma separated subset")
    parser.add_argument("--attempts", type=int, default=2, help="variants per emotion")
    parser.add_argument("--refine-strength", type=float, default=0.0,
                        help="img2img strength from the Normal base (0 disables)")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    spec = load_characters()
    data = spec["characters"][args.character]
    atlas = None
    out_dir = args.out or (GENERATED / args.character)
    out_dir.mkdir(parents=True, exist_ok=True)
    pipe = load_pipeline(args.model)
    emotions = list(data["emotions"])
    if args.emotions:
        emotions = [e for e in args.emotions.split(",") if e]
    meta = {"character": args.character, "model": args.model, "seed": args.seed,
            "steps": args.steps, "guidance": args.guidance, "images": []}
    for index, emotion in enumerate(emotions):
        prompt, negative = build_prompt(spec, args.character, emotion)
        for attempt in range(args.attempts):
            seed = args.seed + index * 17 + attempt * 101
            width, height = generation_size(960, 1707) if "full body" in data["framing"] else generation_size(1300, 2048)
            image = generate(pipe, prompt, negative, width, height, seed, args.steps, args.guidance)
            raw_path = out_dir / ("%s-%02d-%d-raw.png" % (emotion, attempt, seed))
            image.save(raw_path)
            rgba = trim(matte_white(image))
            cut_path = out_dir / ("%s-%02d-%d.png" % (emotion, attempt, seed))
            rgba.save(cut_path)
            meta["images"].append({"emotion": emotion, "attempt": attempt, "seed": seed,
                                   "prompt": prompt, "negative": negative,
                                   "size": [width, height], "raw": str(raw_path), "cut": str(cut_path)})
            print(emotion, attempt, seed, cut_path, flush=True)
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
