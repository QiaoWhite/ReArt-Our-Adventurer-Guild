"""Batch anime character art through the free Animagine XL 4.0 Hugging Face Space.

Headless HTTP (gradio_client), no login, no watermark, no visible window.  Each
character uses one fixed seed so all its emotions share the same composition;
only the expression tags change.
"""
import argparse
import json
import re
import shutil
import time
import traceback
from pathlib import Path

from gradio_client import Client

SPACE = "Asahina2K/animagine-xl-4.0"
OUT_ROOT = Path("F:/dsh-tmp/hf-gen")
LOG = OUT_ROOT / "batch.log"

STYLE = ("masterpiece, best quality, high score, absurdres, very aesthetic, "
         "clean lineart, anime coloring, cel shading, detailed eyes, "
         "full body, standing, solo, white background, simple background")
NEGATIVE = ("realistic, photorealistic, 3d, render, painterly, sketch, monochrome, greyscale, "
            "lowres, bad anatomy, bad hands, extra fingers, watermark, text, signature, "
            "multiple views, cropped, out of frame, scenery, garden, plants, background objects, "
            "paint splash, ground shadow, shadow, gradient background")

CHARACTERS = {
    "Fiola": {
        "seed": 20261208,
        "tags": ("1girl, young woman, long blonde hair, side-parted bangs, twin braids, "
                 "round wire-rim glasses, white puffy short-sleeved blouse, black bowtie, "
                 "orange gem brooch at chest, brown leather belt, long dark grey skirt, "
                 "black pantyhose, brown shoes, hands clasped in front"),
        "expressions": {
            "Normal": "neutral expression, closed mouth, looking at viewer",
            "Smiling": "gentle smile, closed mouth, looking at viewer",
            "Happy": "happy, open mouth smile, cheerful, looking at viewer",
            "Sad": "sad, downturned eyes, closed mouth, looking down",
            "SadSmile": "teary eyes, sad smile, closed mouth",
            "Worried": "worried, furrowed brows, closed mouth",
            "Serious": "serious expression, determined, closed mouth",
            "Angry": "angry, frown, glaring",
            "Custom": "shy, blushing, looking away",
        },
    },
    "Selene": {
        "seed": 20261209,
        "tags": ("1girl, young woman, long pink hair, twin braids, white fox ears hood, "
                 "white hooded cloak, long dark grey coat with gold trim, wide sleeves, "
                 "arms crossed, closed eyes, calm and mysterious"),
        "expressions": {
            "Normal": "closed eyes, calm expression",
            "Smiling": "closed eyes, gentle smile",
            "Angry": "closed eyes, displeased expression, frown",
        },
    },
    "Witch": {
        "seed": 20261210,
        "tags": ("1girl, pale skin, very long black hair covering one eye, red lips, "
                 "white horned bone mask on face, dark purple robe with fur collar, "
                 "gold waist ornament, mysterious witch"),
        "expressions": {
            "Normal": "neutral expression, mask, looking at viewer",
            "Custom": "slight smile, mask, looking at viewer",
        },
    },
    "Shen": {
        "seed": 20261211,
        "tags": ("1boy, adult man, long black hair, high ponytail, white haori with black trim, "
                 "gold decorations, white fox mask worn on the side of the head, green gem earring, "
                 "dark blue sash, katana at waist, calm"),
        "expressions": {
            "Normal": "neutral expression, closed mouth",
            "Smiling": "gentle smile, closed mouth",
        },
    },
    "Yu": {
        "seed": 20261212,
        "tags": ("1boy, adult man, long black hair, high ponytail, white haori with black trim, "
                 "dark blue sash, holding a blue cloth bundle in both arms, gentle"),
        "expressions": {
            "Normal": "neutral expression, closed mouth",
            "Custom": "warm smile, closed mouth",
        },
    },
    "Misasa": {
        "seed": 20261213,
        "tags": ("1girl, tanned skin, muscular, purple hair in a high ponytail, "
                 "green tribal sleeveless outfit with white fur trim, brown leather bracers, "
                 "green cloth wrap skirt with fur hem, hands on hips, confident"),
        "expressions": {
            "Normal": "confident expression, closed mouth, looking at viewer",
        },
    },
}
ALIASES = {"Fiola": {"Custom01": "Custom", "StandardSprite": "Normal"}}


def log(text):
    line = time.strftime("%H:%M:%S ") + text
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as stream:
        stream.write(line + "\n")


def generate(client, character, expression, prompt):
    result = client.predict(
        prompt, NEGATIVE, CHARACTERS[character]["seed"], 832, 1216, 7.0, 28,
        "Euler a", "832 x 1216", "Anim4gine", False, 0.55, 1.5, True,
        api_name="/generate")
    images = result[0] if isinstance(result, tuple) else result
    for item in images or []:
        path = item.get("image") if isinstance(item, dict) else item
        if path:
            target = OUT_ROOT / character / (expression + ".png")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
            return target
    raise RuntimeError("space returned no image")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--characters", default="Fiola")
    parser.add_argument("--retries", type=int, default=3)
    args = parser.parse_args()
    names = [n.strip() for n in args.characters.split(",") if n.strip()]
    client = None
    for character in names:
        config = CHARACTERS[character]
        for expression, expression_tags in config["expressions"].items():
            target = OUT_ROOT / character / (expression + ".png")
            if target.is_file() and target.stat().st_size > 50000:
                log("%s/%s cached" % (character, expression))
                continue
            prompt = "%s, %s, %s" % (config["tags"], expression_tags, STYLE)
            for attempt in range(1, args.retries + 1):
                try:
                    if client is None:
                        client = Client(SPACE, verbose=False)
                    started = time.time()
                    saved = generate(client, character, expression, prompt)
                    log("%s/%s ok %.1fs -> %s" % (character, expression,
                                                  time.time() - started, saved.name))
                    break
                except Exception as exc:
                    log("%s/%s attempt %d failed: %s %s" % (
                        character, expression, attempt, type(exc).__name__, str(exc)[:160]))
                    client = None
                    time.sleep(5)
            else:
                log("%s/%s GIVING UP" % (character, expression))
            time.sleep(2)
    (OUT_ROOT / "generated.json").write_text(json.dumps(
        {c: sorted(p.name for p in (OUT_ROOT / c).glob("*.png"))
         for c in names if (OUT_ROOT / c).is_dir()}, indent=2))
    log("ALL_DONE")


if __name__ == "__main__":
    main()
