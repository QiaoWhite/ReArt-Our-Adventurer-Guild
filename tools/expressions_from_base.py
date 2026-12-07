"""Generate consistent emotion variants by editing only the face of one base portrait.

A single high-quality base illustration defines the whole character (hair,
outfit, proportions, palette).  For every emotion the face region is re-drawn
with a local diffusion pass and composited back through a feathered ellipse
mask, so the body and identity stay pixel-identical across all expressions.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFilter

MODEL_DIR = "F:/dsh-tmp/models/counterfeit-v2.5"
STYLE = ("masterpiece, best quality, anime style, cel shading, clean lineart, detailed eyes, "
         "1girl, long straight blonde hair, round glasses, white blouse, brown leather corset, "
         "soft light, white background")
NEGATIVE = ("lowres, bad anatomy, bad hands, bad face, text, watermark, signature, blurry, "
            "3d, realistic, multiple views, extra limbs")


def load_pipeline():
    from diffusers import StableDiffusionPipeline
    from diffusers.schedulers import DPMSolverMultistepScheduler

    pipe = StableDiffusionPipeline.from_single_file(
        MODEL_DIR + "/Counterfeit-V2.5_fp16.safetensors",
        config=MODEL_DIR,
        torch_dtype=torch.float32,
        safety_checker=None,
        requires_safety_checker=False,
    )
    pipe.scheduler = DPMSolverMultistepScheduler.from_config(
        pipe.scheduler.config, use_karras_sigmas=True, algorithm_type="dpmsolver++")
    pipe = pipe.to("cuda")
    pipe.set_progress_bar_config(disable=True)
    return pipe


def face_edit(pipe, base, box, prompt, strength, seed, steps=24):
    crop = base.crop(box)
    width, height = crop.size
    scale = 512 / max(width, height)
    resized = crop.resize((max(64, int(width * scale)), max(64, int(height * scale))),
                          Image.Resampling.LANCZOS)
    generator = torch.Generator(device="cuda").manual_seed(seed)
    result = pipe(prompt=prompt, negative_prompt=NEGATIVE, image=resized,
                  strength=strength, num_inference_steps=steps, guidance_scale=6.5,
                  generator=generator).images[0]
    return result.resize((width, height), Image.Resampling.LANCZOS)


def composite(base, patch, box, mask):
    out = base.copy()
    out.paste(patch, box[:2], mask.crop(box))
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--character", default="Fiola")
    parser.add_argument("--strength", type=float, default=0.55)
    parser.add_argument("--only", default=None)
    args = parser.parse_args()
    base = Image.open(args.base).convert("RGB")
    width, height = base.size
    box = (int(width * 0.28), int(height * 0.02), int(width * 0.72), int(height * 0.22))
    # feathered ellipse covering eyes / nose / mouth only
    mask = Image.new("L", base.size, 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse((int(width * 0.345), int(height * 0.055),
                  int(width * 0.655), int(height * 0.195)), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(12))
    expressions = {
        "Normal": "neutral calm expression, closed mouth, looking at viewer",
        "Smiling": "gentle warm smile, happy eyes",
        "Happy": "cheerful happy smile, sparkling eyes",
        "Sad": "sad expression, eyebrows raised inward, downcast eyes",
        "SadSmile": "sad smile, pained gentle smile, teary eyes",
        "Serious": "serious expression, straight face, calm determined eyes",
        "Angry": "angry expression, furrowed brows, sharp eyes",
        "Worried": "worried expression, concerned eyes, slight frown",
        "Custom": "soft confident smile, hand on chest",
    }
    only = args.only.split(",") if args.only else None
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    pipe = load_pipeline()
    meta = {"base": str(args.base), "box": box, "strength": args.strength, "items": {}}
    for index, (emotion, expression) in enumerate(expressions.items()):
        if only and emotion not in only:
            continue
        prompt = STYLE + ", " + expression
        started = time.time()
        patch = face_edit(pipe, base, box, prompt, args.strength, seed=100 + index * 31)
        edited = composite(base, patch, box, mask)
        path = out_dir / ("%s-00-emotion.png" % emotion)
        edited.save(path)
        meta["items"][emotion] = {"file": str(path), "prompt": prompt,
                                  "seconds": round(time.time() - started, 1)}
        print("emotion", emotion, round(time.time() - started, 1), flush=True)
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()