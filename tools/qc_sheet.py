"""Render every dialogue frame from two named game copies and record QC evidence."""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageStat
from UnityPy import load
from UnityPy.export.SpriteHelper import (
    SpritePackingMode,
    SpritePackingRotation,
    SpriteSettings,
    mask_sprite,
    render_sprite_mesh,
)
from UnityPy.helpers.MeshHelper import MeshHandler

import guild_assets as ga

GAME_DATA = "Our Adventuring Guild_Data"
BUILD = Path("F:/dsh-tmp/build-game")
CLEAN = Path("F:/dsh-tmp/guild-clean")
WORK = Path("F:/dsh-tmp/guildwork")
RELEASE = Path(__file__).resolve().parents[1] / "Release"
ROTATIONS = {
    SpritePackingRotation.kSPRFlipHorizontal: Image.Transpose.FLIP_LEFT_RIGHT,
    SpritePackingRotation.kSPRFlipVertical: Image.Transpose.FLIP_TOP_BOTTOM,
    SpritePackingRotation.kSPRRotate180: Image.Transpose.ROTATE_180,
    SpritePackingRotation.kSPRRotate90: Image.Transpose.ROTATE_270,
}


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def visible_bounds(image):
    return image.getchannel("A").point(lambda alpha: 255 if alpha >= 16 else 0).getbbox()


def data_root(game):
    game = Path(game).resolve()
    root = game if game.name == GAME_DATA else game / GAME_DATA
    if not root.is_dir():
        raise FileNotFoundError(f"No game data directory: {root}")
    return root


class AtlasSource:
    def __init__(self, game, container, atlas_name):
        self.root = data_root(game)
        self.archive = None
        if container == "main-bundle" or container == "dlc-bundle":
            get_bundle = ga.main_bundle if container == "main-bundle" else ga.dlc_bundle
            self.path = get_bundle(self.root)
            self.archive = ga.Archive(self.path)
            env = self.archive.env()
        else:
            name = container.removeprefix("top:")
            if Path(name).name != name or not name.endswith(".assets"):
                raise ValueError(f"Unrecognized container: {container}")
            self.path = self.root / name
            env = load(str(self.path))
        self.atlas = ga.atlas_info(env, {atlas_name})[atlas_name]
        self.entries = {item["name"]: item for item in self.atlas["sprites"]}
        if len(self.entries) != len(self.atlas["sprites"]):
            raise ValueError(f"Ambiguous duplicate sprite names in {self.path}")

    def _texture(self, reader):
        record = ga.texture_record(reader)
        if self.archive:
            start = self.archive.nodes[record["node"]][0] + record["offset"]
            raw = self.archive.read(start, start + record["size"])
        else:
            with (self.root / record["stream"]).open("rb") as stream:
                stream.seek(record["offset"])
                raw = stream.read(record["size"])
        if len(raw) != record["size"]:
            raise OSError(f"Incomplete texture stream for {record['name']}")
        return ga.decode_bytes(raw, record).convert("RGBA"), hashlib.sha256(raw).hexdigest()

    def frames(self, names):
        groups = {}
        for name in names:
            sprite = self.entries[name]["sprite"]
            rd = self.atlas["render"][sprite.m_RenderDataKey]
            if not rd.texture:
                raise ValueError(f"No texture for {name} in {self.path}")
            key = (rd.texture.m_FileID, rd.texture.m_PathID)
            groups.setdefault(key, []).append((name, sprite, rd))

        result = {}
        for coordinates in groups.values():
            page, texture_hash = self._texture(coordinates[0][2].texture.deref())
            texture = page.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            del page
            for name, sprite, rd in coordinates:
                if rd.alphaTexture:
                    raise ValueError(f"Separate alphaTexture requires renderer-specific QC: {name}")
                if rd.downscaleMultiplier != 1:
                    raise ValueError(f"Unsupported scaled atlas sprite for {name}: {rd.downscaleMultiplier}")
                image = render_sprite(texture, sprite, rd)
                result[name] = {
                    "image": image,
                    "texture_stream_sha256": texture_hash,
                    "sprite_object_sha256": hashlib.sha256(sprite.object_reader.get_raw_data()).hexdigest(),
                    "sprite_sha256": hashlib.sha256(image.convert("RGBa").tobytes()).hexdigest(),
                    "path_id": sprite.object_reader.path_id,
                    "texture_path_id": rd.texture.m_PathID,
                    "rect": self.entries[name]["rect"],
                    "texture_rect_offset": [rd.textureRectOffset.x, rd.textureRectOffset.y],
                    "atlas_rect_offset": [rd.atlasRectOffset.x, rd.atlasRectOffset.y],
                    "mesh_vertices": sprite.m_RD.m_VertexData.m_VertexCount,
                    "bones": len(sprite.m_Bones or []),
                    "settings_raw": rd.settingsRaw,
                    "pivot": self.entries[name]["pivot"],
                    "pixels_to_units": sprite.m_PixelsToUnits,
                    "size": image.size,
                    "alpha_bounds": visible_bounds(image),
                }
        return result


def render_sprite(texture, sprite, render_data):
    # UnityPy's mesh helpers operate on images with a bottom-left origin.
    settings = SpriteSettings(render_data.settingsRaw)
    rect = render_data.textureRect
    cropped = texture.crop((rect.x, rect.y, rect.x + rect.width, rect.y + rect.height))
    if settings.packed and settings.packingRotation in ROTATIONS:
        cropped = cropped.transpose(ROTATIONS[settings.packingRotation])
    if settings.packingMode == SpritePackingMode.kSPMTight:
        mesh = MeshHandler(sprite.m_RD, sprite.object_reader.version)
        mesh.process()
        if mesh.m_UV0 and any(u or v for u, v in mesh.m_UV0):
            cropped = render_sprite_mesh(sprite, mesh, texture)
        else:
            cropped = mask_sprite(sprite, mesh, cropped)
    return cropped.transpose(Image.Transpose.FLIP_TOP_BOTTOM)


def normalized(image, bounds):
    if bounds is None:
        return None
    cropped = image.crop(bounds).resize((96, 192), Image.Resampling.LANCZOS)
    background = Image.new("RGBA", cropped.size, "#34313c")
    return Image.alpha_composite(background, cropped).convert("RGB")


def frame_delta(left, right):
    frames = [normalized(item["image"], item["alpha_bounds"]) for item in (left, right)]
    if any(frame is None for frame in frames):
        return None
    return round(sum(ImageStat.Stat(ImageChops.difference(*frames)).mean) / (3 * 255), 6)


def cell_art(canvas, frame, left, top, box, scale):
    image = frame["image"]
    resized = image.resize((max(1, round(image.width * scale)),
                            max(1, round(image.height * scale))), Image.Resampling.LANCZOS)
    width, height = box
    canvas.paste(resized, (left + (width - resized.width) // 2, top + height - resized.height),
                 resized.getchannel("A"))


def snapshot(game, container, atlas):
    source = AtlasSource(game, container, atlas)
    return source.path, file_hash(source.path), source.frames(source.entries)


def readback(character, metadata, baseline, candidate, container, output, require_changed):
    before_path, before_hash, before_frames = snapshot(baseline, container, metadata["atlas"])
    gc.collect()
    after_path, after_hash, after_frames = snapshot(candidate, container, metadata["atlas"])
    gc.collect()
    groups = metadata["groups"]
    names = [name for members in groups.values() for name in members]
    if len(names) != len(set(names)):
        raise ValueError(f"Duplicate frames in {character} metadata")
    unmapped = sorted((set(before_frames) | set(after_frames)) - set(names))
    if unmapped:
        # Expose every unmapped sprite on the board for review, even non-dialogue accessory layers.
        groups = {**groups, "Unmapped": unmapped}
        names += unmapped
    missing_baseline = set(names) - set(before_frames)
    missing_candidate = set(names) - set(after_frames)
    if missing_baseline or missing_candidate:
        raise ValueError(
            f"{container} frame mismatch; baseline={sorted(missing_baseline)}, "
            f"candidate={sorted(missing_candidate)}"
        )
    rows = [(group, frames[offset:offset + 4]) for group, frames in groups.items()
            for offset in range(0, len(frames), 4)]
    panel_width, panel_height, row_height, heading = 144, 250, 300, 64
    sheet = Image.new("RGB", (2 * panel_width * max(len(frames) for _, frames in rows) + 24,
                              len(rows) * row_height + heading), "#22212b")
    draw = ImageDraw.Draw(sheet)
    draw.text((12, 8), f"{character}  |  {container}  |  {len(names)} frames", fill="#fff2d3")
    draw.text((12, 26), f"Baseline {before_hash[:12]}   Candidate {after_hash[:12]}", fill="#bec6e0")
    report = []
    previous = {}
    for row, (group, frames) in enumerate(rows):
        top = heading + row * row_height
        images = [side[name]["image"] for side in (before_frames, after_frames) for name in frames]
        scale = min(
            (panel_width - 8) / max(image.width for image in images),
            (panel_height - 8) / max(image.height for image in images),
        )
        for number, name in enumerate(frames):
            left = 12 + number * 2 * panel_width
            pair = before_frames[name], after_frames[name]
            draw.text((left + 4, top + 1), name, fill="#fff2d3")
            for side, (frame, label) in enumerate(zip(pair, ("Retail", "Readback"))):
                x = left + side * panel_width
                panel_top = top + 18
                draw.rectangle((x + 1, panel_top, x + panel_width - 2, panel_top + panel_height),
                               fill="#36333e")
                cell_art(sheet, frame, x, panel_top, (panel_width, panel_height), scale)
                bounds = frame["alpha_bounds"]
                size = "blank" if bounds is None else f"{bounds[2] - bounds[0]}x{bounds[3] - bounds[1]}"
                draw.text((x + 4, panel_top + panel_height + 5), f"{label}  alpha {size}", fill="#eadfc4")
            original_bounds, candidate_bounds = [frame["alpha_bounds"] for frame in pair]
            height_ratio = None
            if original_bounds and candidate_bounds:
                height_ratio = (candidate_bounds[3] - candidate_bounds[1]) / (original_bounds[3] - original_bounds[1])
            row_info = {"group": group, "sprite": name,
                        "before": {k: v for k, v in pair[0].items() if k != "image"},
                        "after": {k: v for k, v in pair[1].items() if k != "image"},
                        "same_visible_bytes": pair[0]["size"] == pair[1]["size"]
                        and pair[0]["sprite_sha256"] == pair[1]["sprite_sha256"],
                        "alpha_height_ratio": height_ratio,
                        "baseline_delta_from_previous_frame": None,
                        "candidate_delta_from_previous_frame": None}
            if group in previous:
                row_info["baseline_delta_from_previous_frame"] = frame_delta(previous[group][0], pair[0])
                row_info["candidate_delta_from_previous_frame"] = frame_delta(previous[group][1], pair[1])
            previous[group] = pair
            report.append(row_info)
    suffix = "" if container == "main-bundle" else "-" + container.removeprefix("top:").removesuffix(".assets")
    out = output / f"NPC-{character}-Readback{suffix}.jpg"
    missing = [item["sprite"] for item in report if not item["after"]["alpha_bounds"]]
    unchanged = [item["sprite"] for item in report if item["same_visible_bytes"]]
    frozen = [item["sprite"] for item in report
              if (item["baseline_delta_from_previous_frame"] or 0) >= .00015
              and item["candidate_delta_from_previous_frame"] is not None
              and item["candidate_delta_from_previous_frame"]
              <= min(.0005, item["baseline_delta_from_previous_frame"] * .30)]
    sheet.save(out, quality=94)
    document = {
        "character": character,
        "atlas": metadata["atlas"],
        "container": container,
        "baseline": str(before_path),
        "candidate": str(after_path),
        "baseline_sha256": before_hash,
        "candidate_sha256": after_hash,
        "unmapped": unmapped,
        "blank": missing,
        "unchanged": unchanged,
        "possible_frozen_frames": frozen,
        "frames": report,
    }
    out.with_suffix(".json").write_text(json.dumps(document, ensure_ascii=False, indent=2),
                                       encoding="utf-8")
    print(f"{out} — {len(names)} frames, {len(unchanged)} unchanged, "
          f"{len(missing)} blank, {len(frozen)} flagged for animation review")
    return not (missing or (require_changed and unchanged) or unmapped)


def generated_preview(character, metadata, gen_root, output):
    groups = metadata["groups"]
    width, height = 225, 290
    sheet = Image.new("RGB", (4 * width, height * len(groups)), "#252532")
    draw = ImageDraw.Draw(sheet)
    gen_dir = gen_root / character
    for index, name in enumerate(groups):
        top = index * height
        candidates = list(gen_dir.glob(name + "-*.png"))
        if not candidates and name.rstrip("0123456789") != name:
            candidates = list(gen_dir.glob(name.rstrip("0123456789") + "-*.png"))
        pairs = sorted((path.with_name(path.stem + "-raw.png"), path)
                       for path in candidates if not path.name.endswith("-raw.png"))
        draw.text((8, top + 5), name, fill="#e9dcbf")
        for attempt, pair in enumerate(pairs[:2]):
            for side, path in enumerate(pair):
                column = attempt * 2 + side
                if not path.is_file():
                    draw.text((column * width + 8, top + 24), "Raw input unavailable", fill="#bea99c")
                    continue
                with Image.open(path) as source:
                    image = source.convert("RGBA")
                image.thumbnail((width - 12, height - 44), Image.Resampling.LANCZOS)
                left = column * width + (width - image.width) // 2
                sheet.paste(image, (left, top + 40), image.getchannel("A"))
                draw.text((column * width + 8, top + 25), "Source" if side == 0 else "Matte",
                          fill="#e9dcbf")
    out = output / f"NPC-{character}-Gen.jpg"
    sheet.save(out, quality=94)
    print(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--gen", metavar="CHARACTER")
    action.add_argument("--after", metavar="CHARACTER")
    parser.add_argument("--before-game", type=Path, default=CLEAN)
    parser.add_argument("--after-game", type=Path, default=BUILD)
    parser.add_argument("--container", action="append", help="Example: main-bundle or top:sharedassets1.assets")
    parser.add_argument("--meta-root", type=Path, default=WORK / "assets" / "characters")
    parser.add_argument("--gen-root", type=Path, default=WORK / "generated")
    parser.add_argument("--output", type=Path, default=RELEASE)
    parser.add_argument("--require-changed", action="store_true")
    args = parser.parse_args()
    character = args.gen or args.after
    if Path(character).name != character:
        parser.error("Character must be a single directory name")
    metadata = json.loads((args.meta_root / character / "character.json").read_text(encoding="utf-8-sig"))
    args.output.mkdir(parents=True, exist_ok=True)
    if args.gen:
        generated_preview(character, metadata, args.gen_root, args.output)
        return 0
    containers = args.container or metadata["containers"]
    results = [readback(character, metadata, args.before_game, args.after_game, container,
                        args.output, args.require_changed)
               for container in dict.fromkeys(containers)]
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
