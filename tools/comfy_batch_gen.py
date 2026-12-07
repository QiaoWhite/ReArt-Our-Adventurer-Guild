"""Batch-generate NPC dialogue portraits through a local ComfyUI HTTP API.

Reads the anime prompt cards (F:/dsh-tmp/npc-art/prompt-cards.json, the
machine-readable twin of ArtSources/Style/Anime-Prompt-Cards.md) and submits one
text-to-image workflow per character and expression group:

    CheckpointLoaderSimple -> CLIPSetLastLayer -> CLIPTextEncode (prompt chunks)
    -> ConditioningConcat -> EmptyLatentImage -> KSampler -> VAEDecode -> SaveImage

The prompt asks for a solid chroma-key background (green by default, magenta for
characters whose palette contains green) so the matte step can remove the hair
and arm gaps that a white background would leave as holes.

Outputs
-------
  <out>/<character>/<group>.png                  raw generated image
  <matted>/<character>/<group>-00-doubao.png     chroma-key matted RGBA
  <matted>/manifest.json                         sha256 + content height

Usage
-----
  python comfy_batch_gen.py --dry-run --characters Barret,Merchant,Emily
  python comfy_batch_gen.py --characters Barret,Merchant,Emily --steps 28
  python comfy_batch_gen.py --list-models
  python comfy_batch_gen.py --matted-only --characters Barret

The script is safe to run before ComfyUI is up: --dry-run validates the prompt
cards, prints the workflow that would be submitted and the job statistics
without contacting the server.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

import numpy as np
from PIL import Image

DEFAULT_CARDS = Path("F:/dsh-tmp/npc-art/prompt-cards.json")
DEFAULT_OUT = Path("F:/dsh-tmp/npc-art/anime")
DEFAULT_MATTED = Path("F:/dsh-tmp/npc-art/anime-matted")
DEFAULT_URL = "http://127.0.0.1:8188"
DEFAULT_MODEL = "animagine-xl-4.0.safetensors"

# Compact §8 style core (kept short so prompts fit the 77-token text encoders;
# the long style text lives in Anime-Prompt-Cards.md section 1).
STYLE_CORE = "masterpiece, best quality, absurdres, anime coloring, cel shading, clean lineart, detailed eyes"

EXPRESSION_TAGS = {
    "Normal": "calm expression, looking at viewer, closed mouth",
    "Smiling": "gentle smile, closed mouth, looking at viewer",
    "Happy": "happy, open mouth, smile, cheerful",
    "Sad": "sad, downturned mouth, looking down, frown",
    "SadSmile": "sad smile, teary eyes, smile",
    "Worried": "worried, furrowed brows, uneasy",
    "Serious": "serious expression, determined, closed mouth",
    "Angry": "angry, frown, v-shaped eyebrows, angry eyes",
    "Surprised": "surprised, wide eyes, open mouth",
    "Confident": "confident, smirk",
    "Eyeroll": "rolling eyes, annoyed",
    "EyeRoll": "rolling eyes, annoyed",
    "Crying": "crying, tears, sad",
    "Custom": "special pose, see character custom note",
    "StandardSprite": "standard full body standing pose",
}
SPECIAL_PREFIXES = {
    "Drunk": "drunk, blush, slightly unfocused eyes",
    "Drunken": "drunk, blush, slightly unfocused eyes",
    "Comedic": "comedic expression, anime anger mark",
}


def expression_tags(group: str) -> str:
    if group in EXPRESSION_TAGS:
        return EXPRESSION_TAGS[group]
    for prefix, tag in SPECIAL_PREFIXES.items():
        if group.startswith(prefix):
            return tag
    return "special pose, see character custom note"


def background_tags(key_color: str) -> str:
    return ("solid green background, chroma key" if key_color == "green"
            else "solid magenta background, chroma key")


def compose_chunks(cards: dict, card: dict, group: str) -> list[str]:
    """Split the positive prompt into <77-token chunks concatenated as conditioning."""
    identity = card.get("identity_tags", "")
    outfit = card.get("outfit_tags", "")
    if group.startswith("Custom") or group == "StandardSprite":
        expression = card.get("custom_note", expression_tags(group))
    else:
        expression = expression_tags(group)
    background = background_tags(card.get("key_color", "green"))
    chunks = [
        ", ".join(part for part in (STYLE_CORE + ", full body, standing, solo", identity) if part),
        outfit,
        ", ".join(part for part in (expression, background) if part),
    ]
    if card.get("pose_tags"):
        chunks.append(card["pose_tags"])
    return chunks


def build_workflow(model: str, prompts: list[str], negative: str, seed: int, steps: int,
                   cfg: float, width: int, height: int, sampler: str, scheduler: str,
                   clip_skip: int) -> dict:
    workflow = {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": model}},
        "4": {"class_type": "EmptyLatentImage",
              "inputs": {"width": width, "height": height, "batch_size": 1}},
        "5": {"class_type": "KSampler",
              "inputs": {"model": ["1", 0], "seed": seed, "steps": steps, "cfg": cfg,
                         "sampler_name": sampler, "scheduler": scheduler, "denoise": 1.0,
                         "positive": None, "negative": ["3", 0], "latent_image": ["4", 0]}},
        "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "7": {"class_type": "SaveImage", "inputs": {"images": ["6", 0],
                                                    "filename_prefix": "guildrepaint/npc"}},
    }
    if clip_skip and clip_skip > 1:
        workflow["8"] = {"class_type": "CLIPSetLastLayer",
                         "inputs": {"clip": ["1", 1], "stop_at_clip_layer": -clip_skip}}
        clip_ref = ["8", 0]
    else:
        clip_ref = ["1", 1]
    positive_refs = []
    for index, text in enumerate(prompts, start=10):
        node_id = str(index)
        workflow[node_id] = {"class_type": "CLIPTextEncode",
                             "inputs": {"text": text, "clip": clip_ref}}
        positive_refs.append([node_id, 0])
    workflow["3"] = {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": clip_ref}}
    condition = positive_refs[0]
    for position, ref in enumerate(positive_refs[1:], start=20):
        node_id = str(position)
        workflow[node_id] = {"class_type": "ConditioningConcat",
                             "inputs": {"conditioning_to": condition, "conditioning_from": ref}}
        condition = [node_id, 0]
    workflow["5"]["inputs"]["positive"] = condition
    return workflow


def http_json(url: str, payload: dict | None = None, timeout: float = 30.0):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def server_ready(base: str) -> bool:
    try:
        http_json(base.rstrip("/") + "/system_stats", timeout=5)
        return True
    except Exception:
        return False


def list_models(base: str) -> list[str]:
    info = http_json(base.rstrip("/") + "/object_info/CheckpointLoaderSimple")
    options = (info.get("CheckpointLoaderSimple", {})
               .get("input", {}).get("required", {}).get("ckpt_name", []))
    if options and isinstance(options[0], list):
        return options[0]
    return []


def generate_one(base: str, workflow: dict, target: Path, timeout: float, poll: float) -> Path:
    client_id = uuid.uuid4().hex
    response = http_json(base.rstrip("/") + "/prompt", {"prompt": workflow, "client_id": client_id})
    prompt_id = response.get("prompt_id")
    if not prompt_id:
        raise RuntimeError("ComfyUI rejected the workflow: " + json.dumps(response)[:400])
    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(poll)
        try:
            history = http_json(base.rstrip("/") + "/history/" + prompt_id, timeout=30)
        except urllib.error.URLError:
            continue
        entry = history.get(prompt_id)
        if not entry:
            continue
        status = entry.get("status", {})
        if status.get("status_str") == "error":
            raise RuntimeError("ComfyUI error: " + json.dumps(status.get("messages", []))[:400])
        images = []
        for node in entry.get("outputs", {}).values():
            images.extend(node.get("images", []))
        if not images:
            raise RuntimeError("ComfyUI finished without images: " + json.dumps(entry)[:400])
        image = images[0]
        query = urllib.parse.urlencode({"filename": image["filename"],
                                        "subfolder": image.get("subfolder", ""),
                                        "type": image.get("type", "output")})
        with urllib.request.urlopen(base.rstrip("/") + "/view?" + query, timeout=120) as response:
            blob = response.read()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(blob)
        return target
    raise TimeoutError("ComfyUI job %s did not finish within %ss" % (prompt_id, timeout))


def key_mask(rgb: np.ndarray, key: str) -> np.ndarray:
    r, g, b = rgb[:, :, 0].astype(np.int16), rgb[:, :, 1].astype(np.int16), rgb[:, :, 2].astype(np.int16)
    if key == "green":
        return (g > 110) & (g > r + 40) & (g > b + 40)
    return (r > 110) & (b > 110) & (r > g + 40) & (b > g + 40)


def estimate_key_color(rgb: np.ndarray, ring: int = 3) -> np.ndarray:
    """Median colour of the image border ring, i.e. the rendered key background."""
    height, width = rgb.shape[:2]
    border = np.concatenate([
        rgb[:ring, :, :].reshape(-1, 3),
        rgb[-ring:, :, :].reshape(-1, 3),
        rgb[:, :ring, :].reshape(-1, 3),
        rgb[:, -ring:, :].reshape(-1, 3),
    ])
    return np.median(border, axis=0)


def matte_keyed(path: Path, key: str, tolerance: float = 105.0) -> Image.Image:
    """Remove the rendered chroma-key background, despill and trim.

    Animagine renders tinted key backgrounds (green ~(108,202,127) or brighter
    ~(61,232,134), magenta ~(242,169,209)) and sometimes adds pale "floor" glows.
    Strategy:
      1. estimate the key colour from the border ring;
      2. candidates = RGB distance to key colour, near-white, or the strong
         key-colour family (bright green / bright magenta);
      3. keep the border-connected candidates and the strongly-coloured key
         pixels anywhere (enclosed key patches between legs/arms are background
         too), so white clothing survives;
      4. drop isolated near-white islands (ground shadows);
      5. despill a 4px edge band (a wider band removes green fringe from hair);
      6. trim to the alpha bounding box.
    """
    from scipy import ndimage

    image = Image.open(path).convert("RGB")
    rgb = np.array(image, dtype=np.int16)
    background = estimate_key_color(rgb)
    distance = np.sqrt(np.sum((rgb - background) ** 2, axis=2))
    near_white = (rgb.min(axis=2) > 226) & ((rgb.max(axis=2) - rgb.min(axis=2)) < 26)
    if key == "green":
        strong = (rgb[:, :, 1] > rgb[:, :, 0] + 50) & (rgb[:, :, 1] > rgb[:, :, 2] + 35) & (rgb[:, :, 1] > 150)
    else:
        strong = (rgb[:, :, 0] > rgb[:, :, 1] + 50) & (rgb[:, :, 2] > rgb[:, :, 1] + 35) & (rgb[:, :, 0] > 150)
    candidate = (distance < tolerance) | near_white | strong
    labels, _count = ndimage.label(candidate)
    border = np.concatenate([labels[0, :], labels[-1, :], labels[:, 0], labels[:, -1]])
    border_labels = {int(label) for label in border if label}
    if border_labels:
        background_mask = np.isin(labels, list(border_labels))
    else:
        background_mask = np.zeros(labels.shape, dtype=bool)
    background_mask |= distance < tolerance * 0.75
    background_mask |= strong
    foreground = ~background_mask
    fg_labels, fg_count = ndimage.label(foreground)
    if fg_count:
        sizes = ndimage.sum(foreground, fg_labels, range(1, fg_count + 1))
        main = int(np.argmax(sizes)) + 1
        for label in range(1, fg_count + 1):
            if label == main:
                continue
            island = fg_labels == label
            if island.sum() > 0.3 * sizes[main - 1]:
                continue
            values = rgb[island]
            if values.shape[0] and values.min(axis=1).mean() > 225 and (values.max(axis=1) - values.min(axis=1)).mean() < 30:
                background_mask |= island
    edge = ndimage.binary_dilation(background_mask, iterations=4) & ~background_mask
    if key == "green":
        for _ in range(2):
            other = np.maximum(rgb[:, :, 0], rgb[:, :, 2])
            spill = np.clip(rgb[:, :, 1] - other, 0, None)
            rgb[:, :, 1] = np.where(edge & (spill > 0), rgb[:, :, 1] - spill, rgb[:, :, 1])
    else:
        for channel in (0, 2):
            for _ in range(2):
                spill = np.clip(rgb[:, :, channel] - rgb[:, :, 1], 0, None)
                rgb[:, :, channel] = np.where(edge & (spill > 0), rgb[:, :, channel] - spill, rgb[:, :, channel])
    rgb = np.clip(rgb, 0, 255).astype(np.uint8)
    alpha = np.where(background_mask, 0, 255).astype(np.uint8)
    matted = Image.fromarray(np.dstack([rgb, alpha]), "RGBA")
    bbox = matted.getchannel("A").getbbox()
    if not bbox:
        raise ValueError("matte removed the whole image: " + str(path))
    return matted.crop(bbox)


def load_cards(path: Path) -> dict:
    if not path.is_file():
        raise SystemExit("prompt cards not found: %s\nRegenerate her role cards first "
                         "(ArtSources/Style/Anime-Prompt-Cards.md)." % path)
    return json.loads(path.read_text(encoding="utf-8"))


def build_jobs(cards: dict, characters: list[str] | None, groups: list[str] | None) -> list[dict]:
    by_role = {card["role"]: card for card in cards["cards"]}
    if characters:
        missing = [name for name in characters if name not in by_role]
        if missing:
            raise SystemExit("unknown character(s): " + ", ".join(missing))
        wanted = characters
    else:
        wanted = [card["role"] for card in cards["cards"]]
    jobs = []
    for role in wanted:
        card = by_role[role]
        selected = card["groups"] if not groups else [g for g in groups if g in card["groups"]]
        for index, group in enumerate(selected):
            negative = cards["negative"]
            if card.get("negative_extra"):
                negative = negative + ", " + card["negative_extra"]
            jobs.append({
                "role": role,
                "group": group,
                "seed": int(card.get("master_seed", 1000)),
                "width": 832,
                "height": 1216,
                "key_color": card.get("key_color", "green"),
                "prompts": compose_chunks(cards, card, group),
                "negative": negative,
            })
    return jobs


def run_matte(jobs: list[dict], out: Path, matted: Path, tolerance: float = 80.0) -> list[dict]:
    manifest = []
    for job in jobs:
        source = out / job["role"] / (job["group"] + ".png")
        if not source.is_file():
            continue
        image = matte_keyed(source, job["key_color"], tolerance)
        target = matted / job["role"] / (job["group"] + "-00-doubao.png")
        target.parent.mkdir(parents=True, exist_ok=True)
        image.save(target)
        manifest.append({"role": job["role"], "group": job["group"],
                         "file": str(target), "size": [image.width, image.height],
                         "content_height": image.height,
                         "sha256": hashlib.sha256(target.read_bytes()).hexdigest()})
        print("matted", job["role"], job["group"], image.size)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cards", type=Path, default=DEFAULT_CARDS)
    parser.add_argument("--characters", default=None, help="comma separated, default all")
    parser.add_argument("--groups", default=None, help="comma separated group filter")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--matted", type=Path, default=DEFAULT_MATTED)
    parser.add_argument("--comfy-url", default=DEFAULT_URL)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--steps", type=int, default=28)
    parser.add_argument("--width", type=int, default=None, help="override render width (default 832)")
    parser.add_argument("--height", type=int, default=None, help="override render height (default 1216)")
    parser.add_argument("--cfg", type=float, default=7.0)
    parser.add_argument("--sampler", default="euler_ancestral")
    parser.add_argument("--scheduler", default="normal")
    parser.add_argument("--clip-skip", type=int, default=2)
    parser.add_argument("--seed", type=int, default=None, help="fixed seed used for every job (same-role consistency)")
    parser.add_argument("--resume", action="store_true", help="skip jobs whose raw image exists")
    parser.add_argument("--dry-run", action="store_true", help="validate and print, do not call ComfyUI")
    parser.add_argument("--print-workflow", action="store_true", help="print one sample workflow JSON")
    parser.add_argument("--list-models", action="store_true")
    parser.add_argument("--matted-only", action="store_true", help="only re-run chroma matte on existing raws")
    parser.add_argument("--key-tolerance", type=float, default=80.0,
                        help="RGB distance from the estimated border key colour treated as background")
    parser.add_argument("--timeout", type=float, default=600.0)
    parser.add_argument("--poll", type=float, default=2.0)
    args = parser.parse_args()

    if args.list_models:
        if not server_ready(args.comfy_url):
            raise SystemExit("ComfyUI is not reachable at " + args.comfy_url)
        print("\n".join(list_models(args.comfy_url)) or "(no checkpoints found)")
        return

    cards = load_cards(args.cards)
    characters = [name.strip() for name in args.characters.split(",")] if args.characters else None
    groups = [name.strip() for name in args.groups.split(",")] if args.groups else None
    jobs = build_jobs(cards, characters, groups)
    if args.width:
        for job in jobs:
            job["width"] = args.width
    if args.height:
        for job in jobs:
            job["height"] = args.height
    if args.seed is not None:
        for job in jobs:
            job["seed"] = args.seed

    if args.matted_only:
        manifest = run_matte(jobs, args.out, args.matted, args.key_tolerance)
        (args.matted / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
        print("matted", len(manifest))
        return

    pending = [job for job in jobs
               if not (args.resume and (args.out / job["role"] / (job["group"] + ".png")).exists())]
    size = (pending[0]["width"], pending[0]["height"]) if pending else (832, 1216)
    print("jobs %d total, %d pending, model %s, %dx%d, steps %d, cfg %.1f, clip-skip %d"
          % (len(jobs), len(pending), args.model, size[0], size[1], args.steps, args.cfg, args.clip_skip))
    by_key = {"green": 0, "magenta": 0}
    for job in pending:
        by_key[job["key_color"]] = by_key.get(job["key_color"], 0) + 1
    print("key backgrounds:", by_key)
    if pending:
        sample_job = pending[0]
        longest = max(len(chunk) for chunk in sample_job["prompts"])
        print("sample job:", json.dumps({k: sample_job[k] for k in
                                         ("role", "group", "seed", "key_color")}, ensure_ascii=False))
        print("positive chunks:", [len(chunk) for chunk in sample_job["prompts"]],
              "longest %d chars (~%d tokens)" % (longest, round(longest / 4)))

    ready = server_ready(args.comfy_url)
    if args.dry_run or not ready:
        sample = build_workflow(args.model, pending[0]["prompts"] if pending else ["test"],
                                cards["negative"], pending[0]["seed"] if pending else 1,
                                args.steps, args.cfg,
                                pending[0]["width"] if pending else 832,
                                pending[0]["height"] if pending else 1216,
                                args.sampler, args.scheduler, args.clip_skip)
        print("server ready:", ready)
        print("workflow nodes:", list(sample))
        if args.print_workflow:
            print(json.dumps(sample, ensure_ascii=False, indent=1))
        if args.dry_run:
            return
        raise SystemExit("ComfyUI not reachable at " + args.comfy_url)

    manifest = []
    for index, job in enumerate(pending):
        target = args.out / job["role"] / (job["group"] + ".png")
        workflow = build_workflow(args.model, job["prompts"], job["negative"], job["seed"],
                                  args.steps, args.cfg, job["width"], job["height"],
                                  args.sampler, args.scheduler, args.clip_skip)
        print("[%d/%d] %s/%s seed %d" % (index + 1, len(pending), job["role"], job["group"], job["seed"]),
              flush=True)
        started = time.time()
        try:
            generate_one(args.comfy_url, workflow, target, args.timeout, args.poll)
            elapsed = round(time.time() - started, 1)
            print("  done in %ss" % elapsed, flush=True)
            manifest.append({"role": job["role"], "group": job["group"], "seed": job["seed"],
                             "file": str(target), "elapsed_s": elapsed})
        except Exception as error:
            print("  FAILED:", type(error).__name__, str(error)[:300], flush=True)
    print("generated", len(manifest))
    matted_manifest = run_matte(pending, args.out, args.matted, args.key_tolerance)
    args.matted.mkdir(parents=True, exist_ok=True)
    (args.matted / "manifest.json").write_text(json.dumps(matted_manifest, ensure_ascii=False, indent=1))
    print("matted", len(matted_manifest))


if __name__ == "__main__":
    main()
