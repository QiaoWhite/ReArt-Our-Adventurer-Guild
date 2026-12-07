"""Export sprite atlases from the bundled or top-level Unity assets.

Single-container interface (unchanged since the first release):
  python export_atlas.py --out DIR --source clean|installed --bundle main
  python export_atlas.py --out DIR --source clean --assets resources.assets --atlas ClassesSpriteAtlas
  python export_atlas.py --inventory OUT.json

Whole clean-copy survey and bulk export (added for the asset survey):
  python export_atlas.py --scan --clean-root F:/dsh-tmp/guild-clean --inventory scan.json
  python export_atlas.py --all --out F:/dsh-tmp/guildwork/assets/clean ^
      --characters F:/dsh-tmp/guildwork/assets/characters ^
      --inventory F:/dsh-tmp/guildwork/atlas-export.json

--all scans every top-level .assets file plus the main and DLC Addressables
bundles, groups atlas copies that are structurally identical across containers
(one output directory per unique atlas, extra content variants get their own
directory), writes pages/, sprites/, atlas.json and sheet.jpg per atlas and,
with --characters, one directory per NPC role holding every dialogue sprite
plus character.json and sheet.jpg.

Every sprite image is a textureRect crop of its atlas page; this is exact for
the shipped atlases, whose packing rotation bits are zero for all 15,000+
packed sprites of the clean build.
"""
from __future__ import annotations

import argparse
import gc
import json
import math
import re
import time
from pathlib import Path

import UnityPy
from PIL import Image, ImageDraw, ImageFont

import guild_assets as ga

CLEAN = Path("F:/dsh-tmp/guild-clean")
INSTALLED = ga.DATA

# Container scan order doubles as the primary-copy priority: Resources first,
# then shared assets by level, then the Addressables bundles.
TOP_ORDER = [
    "resources.assets",
    "sharedassets0.assets",
    "sharedassets1.assets",
    "sharedassets2.assets",
    "sharedassets3.assets",
    "sharedassets4.assets",
    "globalgamemanagers.assets",
]
BUNDLE_ORDER = [("main-bundle", ga.BUNDLE_GLOB), ("dlc-bundle", ga.DLC_GLOB)]

# NPC dialogue atlas -> role directory name (order follows the handover list).
CHARACTER_ATLASES = [
    ("Alissa", "AlissaSpriteAtlas"),
    ("Fiola", "Fiola_SpriteAtlas"),
    ("Saintess", "Saintess_SpriteAtlas"),
    ("Selene", "Selene_SpriteAtlas"),
    ("Shen", "Shen_SpriteAtlas"),
    ("Yu", "Yu_SpriteAtlas"),
    ("Misasa", "Misasa_SpriteAtlas"),
    ("Witch", "Witch_SpriteAtlas"),
    ("WitchAlternate", "WitchAlternate_SpriteAtlas"),
    ("Astrid", "Astrid_SpriteAtlas"),
    ("Bai", "BaiSpriteAtlas"),
    ("Barret", "Barret_SpriteAtlas"),
    ("Cecilia", "Cecilia_SpriteAtlas"),
    ("Dary", "Dary_SpriteAtlas"),
    ("Eden", "Eden_SpriteAtlas"),
    ("Elan", "Elan_SpriteAtlas"),
    ("Emily", "Emily_SpriteAtlas"),
    ("Falken", "Falken_SpriteAtlas"),
    ("Gilbert", "Gilbert_SpriteAtlas"),
    ("Hopi", "Hopi_SpriteAtlas"),
    ("Luana", "Luana_SpriteAtlas"),
    ("Majika", "Majika_SpriteAtlas"),
    ("Merchant", "Merchant_SpriteAtlas"),
    ("Nora", "Nora_SpriteAtlas"),
    ("Rogue", "RogueSpriteAtlas"),
    ("Tavi", "Tavi_Atlas"),
    ("Vinzent", "Vinzent_SpriteAtlas"),
    ("Zoldak", "Zoldak_SpriteAtlas"),
    ("Seran", "SeranSpriteAtlas"),
    ("Tsuki", "TsukiSpriteAtlas"),
]
# Sprite names occasionally use a different stem than the atlas name.
ROLE_ALIASES = {"Merchant": ("Mecan",), "Dary": ("Daryl",), "Emily": ("Elmy",)}

_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


# ---------------------------------------------------------------------------
# containers
# ---------------------------------------------------------------------------
class TopLevel:
    """Texture access for one serialized .assets file inside the data folder."""

    kind = "top-assets"

    def __init__(self, data_root, name):
        self.root = Path(data_root)
        self.name = name
        self.key = "top:" + name
        self.file = name
        self.path = self.root / name
        self.env = None
        self._cache = {}

    def load(self):
        self.env = UnityPy.load(str(self.path))
        return self.env

    def close(self):
        self.env = None
        self._cache = {}
        gc.collect()

    def read_texture(self, texture, cache=None):
        try:
            record = ga.texture_record(texture)
        except ValueError:
            # Page texture with inline pixel data (m_StreamData empty).
            image = texture.image
            return image, {
                "name": texture.m_Name,
                "width": image.width,
                "height": image.height,
                "format": int(texture.m_TextureFormat),
                "mips": texture.m_MipCount,
                "stream": None,
                "offset": 0,
                "size": 0,
            }
        key = (record["stream"], record["offset"], record["size"])
        store = self._cache if cache is None else cache
        if key in store:
            return store[key], record
        with (self.root / record["stream"]).open("rb") as src:
            src.seek(record["offset"])
            raw = src.read(record["size"])
        image = ga.decode_bytes(raw, record)
        store[key] = image
        return image, record

    # Backwards compatible alias (older callers used a two-argument lambda).
    def texture(self, texture, cache=None):
        return self.read_texture(texture, cache)


class BundleSource:
    """Texture access for one Addressables UnityFS bundle."""

    kind = "bundle"

    def __init__(self, key, path):
        self.key = key
        self.path = Path(path)
        self.file = self.path.name
        self.archive = None
        self.env = None

    def load(self):
        self.archive = ga.Archive(self.path)
        self.env = self.archive.env()
        return self.env

    def close(self):
        self.env = None
        self.archive = None
        gc.collect()

    def read_texture(self, texture, cache=None):
        try:
            return ga.read_texture(self.archive, texture, cache)
        except ValueError:
            image = texture.image
            return image, {
                "name": texture.m_Name,
                "width": image.width,
                "height": image.height,
                "format": int(texture.m_TextureFormat),
                "mips": texture.m_MipCount,
                "stream": None,
                "offset": 0,
                "size": 0,
            }


def discover(data_root):
    """Fresh container objects for the given data folder, in priority order."""
    data_root = Path(data_root)
    containers = []
    for name in TOP_ORDER:
        path = data_root / name
        if path.exists():
            containers.append(TopLevel(data_root, name))
    for key, glob in BUNDLE_ORDER:
        matches = sorted(data_root.glob(glob))
        if matches:
            containers.append(BundleSource(key, matches[0]))
    return containers


# ---------------------------------------------------------------------------
# scanning
# ---------------------------------------------------------------------------
def atlas_summary(record):
    """JSON-able view of one atlas record."""
    return {
        "name": record["name"],
        "path_id": record["path_id"],
        "pages": {name: ga.page_metadata(tex) for name, tex in record["pages"].items()},
        "sprites": [ga.sprite_metadata(sprite) for sprite in record["sprites"]],
    }


def atlas_signature(summary):
    """Structural identity used to deduplicate the same atlas across containers."""
    pages = tuple(
        sorted(
            (name, meta["width"], meta["height"], meta["format"], meta["mips"])
            for name, meta in summary["pages"].items()
        )
    )
    sprites = tuple(
        sorted(
            (
                sprite["name"],
                sprite["page"],
                tuple(sprite["rect"]),
                round(float(sprite["pivot"][0]), 3),
                round(float(sprite["pivot"][1]), 3),
                sprite["settings"],
            )
            for sprite in summary["sprites"]
        )
    )
    return pages, sprites


def scan_clean(clean_root):
    """Scan every container of the clean copy and return an inventory dict."""
    data_root = Path(clean_root) / "Our Adventuring Guild_Data"
    if not data_root.is_dir():
        raise SystemExit("Clean data folder not found: %s" % data_root)
    inventory = {
        "clean_data": str(data_root),
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "containers": {},
    }
    for container in discover(data_root):
        started = time.time()
        container.load()
        records = ga.atlas_records(container.env)
        inventory["containers"][container.key] = {
            "kind": container.kind,
            "file": container.file,
            "atlas_objects": len(records),
            "atlases": [atlas_summary(record) for record in records],
            "seconds": round(time.time() - started, 1),
        }
        sprites = sum(len(record["sprites"]) for record in records)
        print(
            "%-34s %3d atlas objects %5d sprites %5d pages  %ss"
            % (
                container.key,
                len(records),
                sprites,
                sum(len(record["pages"]) for record in records),
                round(time.time() - started, 1),
            ),
            flush=True,
        )
        container.close()
    return inventory


def build_plan(inventory):
    """One export entry per structurally unique atlas, primary copy first."""
    container_rank = {key: index for index, key in enumerate(inventory["containers"])}
    by_name = {}
    for key, container in inventory["containers"].items():
        for record in container["atlases"]:
            by_name.setdefault(record["name"], []).append((key, record))

    plan = []
    for name in sorted(by_name):
        groups = {}
        for key, record in by_name[name]:
            groups.setdefault(atlas_signature(record), []).append((key, record))
        ordered = sorted(
            groups.items(), key=lambda item: min(container_rank[key] for key, _ in item[1])
        )
        for index, (_, members) in enumerate(ordered):
            members.sort(key=lambda pair: (container_rank[pair[0]], pair[1]["path_id"]))
            primary_key, primary = members[0]
            if index == 0:
                dirname = safe_name(name)
                variant_of = None
            else:
                tag = container_key_tag(primary_key)
                dirname = "%s__%s-%s" % (safe_name(name), tag, primary["path_id"])
                variant_of = safe_name(name)
            plan.append(
                {
                    "name": name,
                    "dir": dirname,
                    "variant_of": variant_of,
                    "primary": primary_key,
                    "primary_path_id": primary["path_id"],
                    "instances": [
                        {"container": key, "path_id": record["path_id"]}
                        for key, record in members
                    ],
                    "page_count": len(primary["pages"]),
                    "sprite_count": len(primary["sprites"]),
                }
            )
    return plan


def assign_characters(plan):
    """Attach role annotations to plan entries; returns role -> plan entry."""
    plan_by_name = {entry["name"]: entry for entry in plan}
    roles = {}
    missing = []
    for role, atlas_name in CHARACTER_ATLASES:
        entry = plan_by_name.get(atlas_name)
        if entry is None:
            missing.append(role)
            continue
        entry.setdefault("characters", []).append(role)
        roles[role] = entry
    return roles, missing


# ---------------------------------------------------------------------------
# naming helpers
# ---------------------------------------------------------------------------
def safe_name(value):
    cleaned = _BAD_CHARS.sub("_", str(value)).strip().rstrip(".")
    return cleaned or "unnamed"


def unique_filename(base, used, extension=".png"):
    candidate = base
    index = 2
    while candidate.lower() in used:
        candidate = "%s__%d" % (base, index)
        index += 1
    used.add(candidate.lower())
    return candidate + extension


def container_key_tag(key):
    if key.startswith("top:"):
        return key[4:].replace(".assets", "")
    return key.replace("-bundle", "")


# ---------------------------------------------------------------------------
# contact sheets
# ---------------------------------------------------------------------------
def load_font(size):
    for path in (
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/msyhbd.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ):
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def make_sheet(out_path, title, items, cell=220, cols=6, bg="#2b2b36", fg="#f0e6d2"):
    """Write a labelled thumbnail grid; items is [(label, PIL image), ...]."""
    items = [
        (str(label), image)
        for label, image in items
        if image is not None and image.width > 0 and image.height > 0
    ]
    if not items:
        return 0
    cols = max(1, min(cols, len(items)))
    rows = math.ceil(len(items) / cols)
    title_height = 32 if title else 4
    label_height = 18
    width = cols * cell
    height = title_height + rows * (cell + label_height)
    sheet = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(sheet)
    if title:
        draw.text((14, 6), title, fill="#e8c76a", font=load_font(18))
    font = load_font(11)
    for index, (label, tile) in enumerate(items):
        col, row = index % cols, index // cols
        thumb = tile.copy()
        if thumb.mode not in ("RGB", "RGBA"):
            thumb = thumb.convert("RGBA")
        thumb.thumbnail((cell - 8, cell - 8), Image.Resampling.LANCZOS)
        x = col * cell + (cell - thumb.width) // 2
        y = title_height + row * (cell + label_height) + (cell - thumb.height) // 2
        if thumb.mode == "RGBA":
            sheet.paste(thumb, (x, y), thumb)
        else:
            sheet.paste(thumb, (x, y))
        text = label
        while text and draw.textlength(text, font=font) > cell - 6:
            text = text[:-1]
        draw.text(
            (col * cell + 4, title_height + row * (cell + label_height) + cell + 2),
            text,
            fill=fg,
            font=font,
        )
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.suffix.lower() in (".jpg", ".jpeg"):
        sheet.save(out_path, quality=92)
    else:
        sheet.save(out_path)
    return len(items)


# ---------------------------------------------------------------------------
# atlas export
# ---------------------------------------------------------------------------
def export_atlas(info, out_dir, page_loader, cache=None, extras=None):
    """Write pages, sprite crops, metadata and a contact sheet for one atlas.

    info is either a ga.atlas_records() record or a ga.atlas_info() entry; both
    expose "pages" (name -> Texture2D) and "sprites" with the same keys the
    original release used.
    """
    out = Path(out_dir)
    (out / "pages").mkdir(parents=True, exist_ok=True)
    (out / "sprites").mkdir(parents=True, exist_ok=True)

    page_images = {}
    pages_meta = {}
    for page_name, tex in info["pages"].items():
        image, _record = page_loader(tex, cache)
        page_images[page_name] = image
        filename = unique_filename(safe_name(page_name.replace("|", "_")), set(), ".png")
        image.save(out / "pages" / filename)
        pages_meta[page_name] = dict(ga.page_metadata(tex), file="pages/" + filename)

    used = set()
    sprites_meta = []
    thumbs = []
    empty = 0
    for sprite in info["sprites"]:
        page = page_images.get(sprite["page"])
        if page is None:
            continue
        tile = ga.sprite_rect_crop(page, sprite)
        if tile.width < 1 or tile.height < 1:
            empty += 1
            continue
        filename = unique_filename(safe_name(sprite["name"]), used, ".png")
        tile.save(out / "sprites" / filename)
        sprites_meta.append(
            {
                "name": sprite["name"],
                "file": "sprites/" + filename,
                "page": sprite["page"],
                "rect": list(sprite["rect"]),
                "pivot": [
                    round(float(sprite["pivot"][0]), 4),
                    round(float(sprite["pivot"][1]), 4),
                ],
                "ppu": sprite["ppu"],
                "bones": len(sprite["bones"]),
                "settings": int(sprite.get("settings", 0)),
            }
        )
        thumbs.append((sprite["name"], tile))

    meta = {
        "atlas": info.get("name") or out.name,
        "path_id": info.get("path_id"),
        "pages": pages_meta,
        "sprites": sprites_meta,
        "empty_sprites": empty,
    }
    if extras:
        meta.update(extras)
    (out / "atlas.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")

    if len(thumbs) > 500:
        # Very large atlases (ClassesSpriteAtlas 2102 sprites) would produce a
        # JPEG taller than the 65,535 px limit; show the pages instead.
        items = [
            (name, page_images[name])
            for name in info["pages"]
            if name in page_images
        ]
        title = "%s  %d sprites / %d pages" % (meta["atlas"], len(thumbs), len(items))
    else:
        items = thumbs
        title = "%s  %d sprites / %d pages" % (
            meta["atlas"],
            len(thumbs),
            len(info["pages"]),
        )
    make_sheet(out / "sheet.jpg", title, items)
    return len(sprites_meta)


# ---------------------------------------------------------------------------
# character export
# ---------------------------------------------------------------------------
def split_frame(name):
    """Split trailing digits into (expression stem, frame digits)."""
    match = re.search(r"(\d+)$", name)
    if not match:
        return name, None
    digits = match.group(1)
    base = name[: match.start()]
    if len(digits) <= 2:
        return base, digits
    # Four digit runs encode expression + frame (Fiola_Custom0103 -> Custom01, 03)
    return base + digits[:-2], digits[-2:]


def expression_label(sprite_name, role):
    base, _frame = split_frame(sprite_name)
    aliases = sorted([role] + list(ROLE_ALIASES.get(role, ())), key=len, reverse=True)
    for alias in aliases:
        if base.lower().startswith(alias.lower()):
            rest = base[len(alias):].strip("_- ")
            if rest:
                return rest
    return base or role


def expression_groups(sprite_names, role):
    groups = {}
    for name in sprite_names:
        _base, frame = split_frame(name)
        label = expression_label(name, role)
        groups.setdefault(label, []).append((frame, name))
    ordered = {}
    for label in sorted(groups):
        frames = groups[label]

        def key(item):
            frame = item[0]
            return (int(frame) if frame and frame.isdigit() else 10**6, item[1])

        ordered[label] = [name for _frame, name in sorted(frames, key=key)]
    return ordered


def export_character(record, role, characters_root, page_loader, cache=None, containers=None):
    """Write one NPC role: every sprite PNG, character.json and sheet.jpg."""
    out = Path(characters_root) / safe_name(role)
    (out / "sprites").mkdir(parents=True, exist_ok=True)
    page_images = {}
    used = set()
    files = {}
    thumbs = []
    bones = 0
    widths = []
    heights = []
    for sprite in sorted(record["sprites"], key=lambda item: item["name"]):
        page = page_images.get(sprite["page"])
        if page is None:
            tex = record["pages"].get(sprite["page"])
            if tex is None:
                continue
            page, _record = page_loader(tex, cache)
            page_images[sprite["page"]] = page
        tile = ga.sprite_rect_crop(page, sprite)
        if tile.width < 1 or tile.height < 1:
            continue
        filename = unique_filename(safe_name(sprite["name"]), used, ".png")
        tile.save(out / "sprites" / filename)
        files[sprite["name"]] = "sprites/" + filename
        if sprite["bones"]:
            bones += 1
        widths.append(sprite["rect"][2])
        heights.append(sprite["rect"][3])
        thumbs.append((sprite["name"], tile))

    meta = {
        "role": role,
        "atlas": record["name"],
        "path_id": record["path_id"],
        "containers": containers or [],
        "sprite_count": len(files),
        "page_count": len(record["pages"]),
        "size_range": {
            "width": [min(widths), max(widths)] if widths else [],
            "height": [min(heights), max(heights)] if heights else [],
        },
        "bones": bones,
        "groups": expression_groups(list(files), role),
        "sprite_files": files,
    }
    (out / "character.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    make_sheet(
        out / "sheet.jpg",
        "%s: %d sprites / %d expression groups" % (role, len(files), len(meta["groups"])),
        thumbs,
        cell=200,
    )
    return meta


# ---------------------------------------------------------------------------
# standalone sprite export (sprites that live outside any SpriteAtlas)
# ---------------------------------------------------------------------------
def export_standalone(env, container, out_root, atlas_sprite_ids=None):
    """Export every non-atlas Sprite of one container, grouped by texture.

    There are ~7,700 standalone sprites in the clean build (item icons, skill and
    status icons, event CGs, class portraits, NPC full-body art, UI pieces).  They
    are grouped by their source texture so each Texture2D is decoded once.
    """
    out = Path(out_root) / container_key_tag(container.key)
    (out / "sprites").mkdir(parents=True, exist_ok=True)
    if atlas_sprite_ids is None:
        atlas_sprite_ids = set()
        for record in ga.atlas_records(env):
            for sprite in record["sprites"]:
                reader = getattr(sprite["sprite"], "object_reader", None)
                if reader is not None:
                    atlas_sprite_ids.add(reader.path_id)
    groups = {}
    skipped = 0
    for obj in env.objects:
        if obj.type.name != "Sprite":
            continue
        if obj.path_id in atlas_sprite_ids:
            continue
        try:
            sprite = obj.read()
            rd = sprite.m_RD
            tex = rd.texture.deref_parse_as_object() if rd.texture else None
        except Exception:
            skipped += 1
            continue
        if tex is None:
            skipped += 1
            continue
        rect = rd.textureRect
        item = {
            "name": sprite.m_Name,
            "path_id": obj.path_id,
            "rect": (round(rect.x), round(rect.y), round(rect.width), round(rect.height)),
            "pivot": (sprite.m_Pivot.x, sprite.m_Pivot.y),
            "ppu": sprite.m_PixelsToUnits,
            "bones": len(sprite.m_Bones or []),
            "settings": int(rd.settingsRaw),
            "has_alpha_texture": bool(getattr(rd, "alphaTexture", None)),
        }
        groups.setdefault(tex.m_Name, {"texture": tex, "sprites": []})["sprites"].append(item)

    used = set()
    entries = []
    for tex_name, group in groups.items():
        image, _record = container.read_texture(group["texture"])
        for item in group["sprites"]:
            tile = ga.sprite_rect_crop(image, item)
            if tile.width < 1 or tile.height < 1:
                continue
            filename = unique_filename(safe_name(item["name"]), used, ".png")
            tile.save(out / "sprites" / filename)
            entries.append(
                {
                    "name": item["name"],
                    "file": "sprites/" + filename,
                    "texture": tex_name,
                    "container": container.key,
                    "rect": list(item["rect"]),
                    "pivot": [
                        round(float(item["pivot"][0]), 4),
                        round(float(item["pivot"][1]), 4),
                    ],
                    "ppu": item["ppu"],
                    "bones": item["bones"],
                    "settings": item["settings"],
                }
            )
    (out / "sprites.json").write_text(
        json.dumps(
            {
                "container": container.key,
                "source": container.file,
                "sprite_count": len(entries),
                "skipped": skipped,
                "textures": len(groups),
                "sprites": entries,
            },
            indent=1,
        ),
        encoding="utf-8",
    )
    make_sheet(
        out / "sheet.jpg",
        "%s standalone sprites: %d" % (container.key, len(entries)),
        [(entry["name"], Image.open(out / entry["file"])) for entry in entries[:200]],
    )
    print("  standalone %-24s %5d sprites from %3d textures" % (container.key, len(entries), len(groups)), flush=True)
    return entries


# ---------------------------------------------------------------------------
# whole-copy export pass
# ---------------------------------------------------------------------------
def export_plan(clean_root, out_root, plan, characters_root=None, force=False, standalone_root=None):
    data_root = Path(clean_root) / "Our Adventuring Guild_Data"
    by_container = {}
    for entry in plan:
        by_container.setdefault(entry["primary"], []).append(entry)

    characters = {}
    standalone = {}
    for container in discover(data_root):
        assigned = by_container.get(container.key) or []
        # Resume support: entries whose atlas.json already exists are skipped
        # before the container is loaded, and role metadata is read back from disk.
        pending = []
        for entry in assigned:
            out_dir = Path(out_root) / entry["dir"]
            if not force and (out_dir / "atlas.json").exists():
                entry["status"] = "exists"
                if characters_root and entry.get("characters"):
                    for role in entry["characters"]:
                        meta_path = Path(characters_root) / role / "character.json"
                        if meta_path.exists():
                            characters[role] = json.loads(meta_path.read_text(encoding="utf-8"))
                continue
            pending.append(entry)
        need_standalone = bool(standalone_root) and not (
            Path(standalone_root) / container_key_tag(container.key) / "sprites.json"
        ).exists()
        if not pending and not need_standalone:
            continue
        print("loading %s (%d atlas exports)" % (container.key, len(pending)), flush=True)
        container.load()
        all_records = ga.atlas_records(container.env)
        records = {record["path_id"]: record for record in all_records}
        atlas_sprite_ids = set()
        for record in all_records:
            for sprite in record["sprites"]:
                reader = getattr(sprite["sprite"], "object_reader", None)
                if reader is not None:
                    atlas_sprite_ids.add(reader.path_id)
        for entry in pending:
            record = records.get(entry["primary_path_id"])
            if record is None:
                entry["status"] = "missing"
                print("  MISSING", entry["name"], entry["primary_path_id"], flush=True)
                continue
            out_dir = Path(out_root) / entry["dir"]
            started = time.time()
            cache = {}
            extras = {
                "source": container.key,
                "variant_of": entry["variant_of"],
                "containers": [instance["container"] for instance in entry["instances"]],
            }
            written = export_atlas(record, out_dir, container.read_texture, cache, extras)
            entry["status"] = "exported"
            entry["sprites_written"] = written
            print(
                "  %-46s %4d sprites %2d pages %.1fs"
                % (entry["dir"], written, len(record["pages"]), time.time() - started),
                flush=True,
            )
            if characters_root and entry.get("characters"):
                for role in entry["characters"]:
                    meta = export_character(
                        record,
                        role,
                        characters_root,
                        container.read_texture,
                        cache,
                        containers=extras["containers"],
                    )
                    characters[role] = meta
                    entry["status"] = "exported+characters"
                    print("     character %-14s %3d sprites" % (role, meta["sprite_count"]), flush=True)
        if standalone_root:
            standalone[container.key] = export_standalone(
                container.env, container, standalone_root, atlas_sprite_ids
            )
        container.close()
    return characters, standalone


# ---------------------------------------------------------------------------
# single-container (legacy) export
# ---------------------------------------------------------------------------
def run_single(args):
    data_root = (
        Path(args.clean_root) / "Our Adventuring Guild_Data"
        if args.source == "clean"
        else Path(INSTALLED)
    )
    wanted = set(args.atlas.split(",")) if args.atlas else None
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    inventory = {}
    bundle_keys = []
    if args.bundle in ("main", "both"):
        bundle_keys.append("main")
    if args.bundle in ("dlc", "both"):
        bundle_keys.append("dlc")
    for bundle_key in bundle_keys:
        path = ga.main_bundle(data_root) if bundle_key == "main" else ga.dlc_bundle(data_root)
        archive = ga.Archive(path)
        infos = ga.atlas_info(archive.env(), wanted)
        cache = {}
        for name, info in sorted(infos.items()):
            loader = lambda tex, c, arc=archive: ga.read_texture(arc, tex, c)
            count = export_atlas(
                info,
                out / name,
                loader,
                cache,
                extras={"atlas": name, "source": bundle_key + "-bundle"},
            )
            inventory[name] = {
                "source": path.name,
                "pages": list(info["pages"]),
                "sprites": len(info["sprites"]),
                "sprites_with_bones": sum(1 for s in info["sprites"] if s["bones"]),
            }
            print(name, count, "sprites", flush=True)
        del archive
        gc.collect()
    if args.assets:
        for asset_name in args.assets.split(","):
            accessor = TopLevel(data_root, asset_name)
            accessor.load()
            infos = ga.atlas_info(accessor.env, wanted)
            cache = {}
            for name, info in sorted(infos.items()):
                loader = lambda tex, c, acc=accessor: acc.read_texture(tex, c)
                count = export_atlas(
                    info,
                    out / name,
                    loader,
                    cache,
                    extras={"atlas": name, "source": "top:" + asset_name},
                )
                inventory[name] = {
                    "source": asset_name,
                    "pages": list(info["pages"]),
                    "sprites": len(info["sprites"]),
                    "sprites_with_bones": sum(1 for s in info["sprites"] if s["bones"]),
                }
                print(asset_name, name, count, "sprites", flush=True)
            accessor.close()
    if args.inventory:
        args.inventory.write_text(json.dumps(inventory, indent=1), encoding="utf-8")
    print("atlases", len(inventory))


# ---------------------------------------------------------------------------
# whole-copy entry point
# ---------------------------------------------------------------------------
def run_all(args):
    if not args.out:
        raise SystemExit("--all requires --out DIR")
    started = time.time()
    if getattr(args, "load_inventory", None):
        inventory = json.loads(args.load_inventory.read_text(encoding="utf-8"))
        print("reusing scan inventory", args.load_inventory, flush=True)
    else:
        inventory = scan_clean(args.clean_root)
    plan = build_plan(inventory)
    _roles, missing = assign_characters(plan)
    out_root = Path(args.out)
    out_root.mkdir(parents=True, exist_ok=True)
    characters_root = Path(args.characters) if args.characters else None

    print(
        "plan: %d atlas directories from %d instances (%d distinct names)"
        % (
            len(plan),
            sum(len(entry["instances"]) for entry in plan),
            len({entry["name"] for entry in plan}),
        ),
        flush=True,
    )
    standalone_root = Path(args.standalone) if args.standalone else None
    if standalone_root:
        standalone_root.mkdir(parents=True, exist_ok=True)
    characters, standalone = export_plan(
        args.clean_root,
        out_root,
        plan,
        characters_root=characters_root,
        force=args.force,
        standalone_root=standalone_root,
    )

    if characters_root:
        merged = {}
        for role, _atlas_name in CHARACTER_ATLASES:
            meta_path = characters_root / role / "character.json"
            if meta_path.exists():
                merged[role] = json.loads(meta_path.read_text(encoding="utf-8"))
        characters = merged
        (characters_root / "characters.json").write_text(
            json.dumps(
                {
                    "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "clean_data": inventory["clean_data"],
                    "roles": characters,
                },
                indent=1,
            ),
            encoding="utf-8",
        )

    statuses = {}
    for entry in plan:
        statuses[entry.get("status", "pending")] = statuses.get(entry.get("status", "pending"), 0) + 1
    summary = {
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "clean_data": inventory["clean_data"],
        "out": str(out_root),
        "characters_root": str(characters_root) if characters_root else None,
        "counts": {
            "containers": len(inventory["containers"]),
            "atlas_instances": sum(len(entry["instances"]) for entry in plan),
            "atlas_directories": len(plan),
            "atlas_names": len({entry["name"] for entry in plan}),
            "variants": sum(1 for entry in plan if entry["variant_of"]),
            "sprites": sum(entry.get("sprite_count", 0) for entry in plan),
            "pages": sum(entry.get("page_count", 0) for entry in plan),
            "characters": len(characters),
            "standalone_sprites": sum(len(entries) for entries in standalone.values()),
            "statuses": statuses,
        },
        "containers": {
            key: {
                "kind": container["kind"],
                "file": container["file"],
                "atlas_objects": container["atlas_objects"],
                "sprites": sum(len(record["sprites"]) for record in container["atlases"]),
                "pages": sum(len(record["pages"]) for record in container["atlases"]),
            }
            for key, container in inventory["containers"].items()
        },
        "plan": plan,
        "characters": characters,
        "standalone": {key: len(entries) for key, entries in standalone.items()},
        "missing_characters": missing,
    }
    if args.inventory:
        args.inventory.parent.mkdir(parents=True, exist_ok=True)
        args.inventory.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    (out_root / "export-index.json").write_text(
        json.dumps(
            {
                "generated": summary["generated"],
                "clean_data": summary["clean_data"],
                "counts": summary["counts"],
                "plan": plan,
            },
            indent=1,
        ),
        encoding="utf-8",
    )
    print("\n=== summary (%.1fs) ===" % (time.time() - started))
    for key, value in summary["counts"].items():
        print("  %-18s %s" % (key, value))
    if missing:
        print("  missing characters:", missing)


# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Export sprite atlases from Unity assets")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--source", choices=["clean", "installed"], default="clean")
    parser.add_argument("--bundle", choices=["main", "dlc", "both", "none"], default="main")
    parser.add_argument("--assets", default=None, help="comma separated .assets file names")
    parser.add_argument("--atlas", default=None, help="comma separated atlas names")
    parser.add_argument("--inventory", type=Path, default=None)
    parser.add_argument("--clean-root", type=Path, default=CLEAN)
    parser.add_argument("--scan", action="store_true", help="scan the clean copy only")
    parser.add_argument("--load-inventory", type=Path, default=None, help="reuse a --scan inventory file")
    parser.add_argument("--all", action="store_true", help="scan + export every unique atlas")
    parser.add_argument("--characters", type=Path, default=None, help="NPC role sprite output dir")
    parser.add_argument("--standalone", type=Path, default=None, help="also export non-atlas sprites here")
    parser.add_argument("--force", action="store_true", help="overwrite existing atlas directories")
    args = parser.parse_args()

    if args.characters:
        args.all = True
    if args.all:
        run_all(args)
    elif args.scan:
        inventory = scan_clean(args.clean_root)
        if args.inventory:
            args.inventory.parent.mkdir(parents=True, exist_ok=True)
            args.inventory.write_text(json.dumps(inventory, indent=1), encoding="utf-8")
        print(
            "scanned %d containers, %d atlas objects"
            % (
                len(inventory["containers"]),
                sum(container["atlas_objects"] for container in inventory["containers"].values()),
            )
        )
    else:
        run_single(args)


if __name__ == "__main__":
    main()