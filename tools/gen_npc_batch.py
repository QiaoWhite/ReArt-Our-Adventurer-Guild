"""Batch-generate all NPC dialogue artwork in one persistent diffusion session.

Loads the model once (the fp16->GPU transfer costs ~3 minutes on this machine),
then walks a job list and writes a raw PNG plus a white-background matte for
every emotion.  A JSONL progress file makes the run resumable: finished jobs are
skipped on a restart.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import torch
from PIL import Image

T0 = time.time()
OUT_ROOT = Path("F:/dsh-tmp/guildwork/generated")
SPEC = Path("F:/dsh-tmp/guildwork/spec/characters.json")
JOBS = Path("F:/dsh-tmp/guildwork/spec/gen_jobs.json")
PROGRESS = Path("F:/dsh-tmp/guildwork/spec/gen_progress.jsonl")
MODEL_DIR = "F:/dsh-tmp/models/counterfeit-v2.5"


def log(*args):
    print(round(time.time() - T0, 1), *args, flush=True)


def matte_white(image, threshold=246, feather=26):
    import numpy as np
    from collections import deque

    rgb = np.asarray(image.convert("RGB"), dtype=np.float32)
    height, width = rgb.shape[:2]
    near_white = np.min(rgb, axis=2) > threshold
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
    alpha = np.where(visited, 0.0, 1.0).astype(np.float32)
    edge = (~visited) & (np.min(rgb, axis=2) > threshold - feather)
    if edge.any():
        lum = np.min(rgb, axis=2)
        alpha[edge] = np.clip((threshold - lum[edge]) / feather, 0.0, 1.0)
    safe = np.maximum(alpha, 0.05)[:, :, None]
    fg = (rgb - (1.0 - alpha[:, :, None]) * 255.0) / safe
    out = np.dstack([np.clip(fg, 0, 255), np.clip(alpha * 255, 0, 255)]).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def trim(image):
    box = image.getchannel("A").getbbox()
    return image.crop(box) if box else image


def generation_size(tile_w, tile_h, height_budget=1024, width_cap=768):
    aspect = tile_w / tile_h
    height = height_budget
    width = int(round(height * aspect / 64.0)) * 64
    if width > width_cap:
        width = width_cap
        height = int(round(width / aspect / 64.0)) * 64
    return max(320, min(width_cap, width)), max(320, min(1152, height))


def build_jobs(spec, characters, tile_sizes, attempts):
    style = spec["_style"]
    jobs = []
    for character in characters:
        data = spec["characters"][character]
        tile_w, tile_h = tile_sizes.get(character, (512, 1024))
        width, height = generation_size(tile_w, tile_h)
        for emotion, expression in data["emotions"].items():
            prompt_parts = [style["quality"], style["style"], data["prompt"],
                            data["framing"], expression, style["background"]]
            prompt = ", ".join(p for p in prompt_parts if p)
            for attempt in range(attempts):
                jobs.append({
                    "character": character,
                    "emotion": emotion,
                    "attempt": attempt,
                    "seed": 1000 + len(jobs) * 37,
                    "width": width,
                    "height": height,
                    "prompt": prompt,
                    "negative": style["negative"],
                })
    return jobs


def load_done():
    done = set()
    if PROGRESS.is_file():
        for line in PROGRESS.read_text().splitlines():
            try:
                row = json.loads(line)
                done.add((row["character"], row["emotion"], row["attempt"]))
            except Exception:
                continue
    return done


def main():
    spec = json.loads(SPEC.read_text())
    config = json.loads(JOBS.read_text())
    characters = config["characters"]
    attempts = config.get("attempts", 1)
    steps = config.get("steps", 18)
    guidance = config.get("guidance", 7.0)
    tile_sizes = {k: tuple(v) for k, v in config.get("tile_sizes", {}).items()}
    jobs = build_jobs(spec, characters, tile_sizes, attempts)
    done = load_done()
    pending = [j for j in jobs if (j["character"], j["emotion"], j["attempt"]) not in done]
    log("jobs", len(jobs), "done", len(done), "pending", len(pending))
    if not pending:
        return
    from diffusers import StableDiffusionPipeline
    from diffusers.schedulers import DPMSolverMultistepScheduler

    t = time.time()
    pipe = StableDiffusionPipeline.from_single_file(
        MODEL_DIR + "/Counterfeit-V2.5_fp16.safetensors",
        config=MODEL_DIR,
        torch_dtype=torch.float32,  # GTX 16 series fp16 convs are broken here; fp32 is also faster
        safety_checker=None,
        requires_safety_checker=False,
    )
    log("loaded", round(time.time() - t, 1))
    pipe.scheduler = DPMSolverMultistepScheduler.from_config(
        pipe.scheduler.config, use_karras_sigmas=True, algorithm_type="dpmsolver++"
    )
    t = time.time()
    pipe = pipe.to("cuda")
    torch.cuda.synchronize()
    log("cuda in", round(time.time() - t, 1))
    pipe.set_progress_bar_config(disable=True)
    try:
        pipe.enable_vae_slicing()
    except Exception:
        pass
    # guard the CLIP 77-token limit
    for job in pending:
        ids = pipe.tokenizer(job["prompt"]).input_ids
        if len(ids) > 75:
            words = job["prompt"].split(", ")
            while words and len(pipe.tokenizer(", ".join(words)).input_ids) > 75:
                words.pop()
            job["prompt"] = ", ".join(words)
            log("trimmed prompt to", len(pipe.tokenizer(job["prompt"]).input_ids), "tokens")
    for index, job in enumerate(pending):
        out_dir = OUT_ROOT / job["character"]
        out_dir.mkdir(parents=True, exist_ok=True)
        image_path = out_dir / ("%s-%02d-%d.png" % (job["emotion"], job["attempt"], job["seed"]))
        raw_path = out_dir / ("%s-%02d-%d-raw.png" % (job["emotion"], job["attempt"], job["seed"]))
        if image_path.is_file() and raw_path.is_file():
            continue
        t = time.time()
        generator = torch.Generator(device="cuda").manual_seed(job["seed"])
        image = pipe(
            prompt=job["prompt"],
            negative_prompt=job["negative"],
            width=job["width"],
            height=job["height"],
            num_inference_steps=steps,
            guidance_scale=guidance,
            generator=generator,
        ).images[0]
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        image.save(raw_path)
        cut = trim(matte_white(image))
        cut.save(image_path)
        row = {"character": job["character"], "emotion": job["emotion"], "attempt": job["attempt"],
               "seed": job["seed"], "size": [job["width"], job["height"]],
               "cut": str(image_path), "raw": str(raw_path),
               "seconds": round(time.time() - t, 1), "prompt": job["prompt"]}
        with PROGRESS.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        log("image", len(done) + index + 1, "/", len(jobs), job["character"], job["emotion"],
            "in", row["seconds"], "s")
    log("DONE")


if __name__ == "__main__":
    main()