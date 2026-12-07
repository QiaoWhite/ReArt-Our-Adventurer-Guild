"""Paint full-body dialogue artwork into sprite atlases and publish patches.

Dialogue sprites are tight-packed atlas sprites without bones.  Unity derives
sprite texcoords from mesh vertex positions relative to the sprite texture
rect, therefore replacing the triangle pair with a rectangle spanning the
original logical bounds is enough to display a redrawn full-tile illustration
without touching the atlas layout.

Two payload optimisations are essential for multi-character batches:

* only the 4x4 blocks overlapping a repainted tile are copied from the fresh
  encoding back into the original mip stream (a naive full-page re-encode would
  change ~70% of the bytes and bloat the patch tenfold);
* a speech group paints a single tile and the remaining frames sample slightly
  inset rects of that tile through the sprite atlas render data, so one
  generated emotion costs one tile instead of four.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import struct
import zlib
from pathlib import Path

import UnityPy
from PIL import Image
import math
from UnityPy.helpers.MeshHelper import MeshHandler

import guild_assets as ga
from bundle_art import layout, sha

QUAD_INDEX = struct.pack("<6H", 0, 1, 2, 0, 2, 3)
BLOCK_BYTES = {10: 8, 12: 16}


# --------------------------------------------------------------------------
# geometry / matte helpers
# --------------------------------------------------------------------------
def fit_art(art, size, fill=1.0, align="bottom", mode="contain", max_overflow=0.03):
    """Scale art into size and centre it on a transparent tile.

    mode="height" fills the tile height so every dialogue frame of a character
    shows at a consistent on-screen size (retail art fills its tile too).  A
    small horizontal overflow is clipped by the paste; if the art is much wider
    than the tile we fall back to a width-limited scale to avoid cutting hair.
    """
    if art.mode != "RGBA":
        art = art.convert("RGBA")
    box = art.getchannel("A").getbbox()
    if not box:
        raise ValueError("dialogue frame is fully transparent")
    art = art.crop(box)
    target = (max(1, round(size[0] * fill)), max(1, round(size[1] * fill)))
    if mode == "height":
        scale = target[1] / art.height
        if art.width * scale > target[0] * (1 + max_overflow):
            scale = target[0] * (1 + max_overflow) / art.width
    else:
        scale = min(target[0] / art.width, target[1] / art.height)
    art = art.resize(
        (max(1, round(art.width * scale)), max(1, round(art.height * scale))),
        Image.Resampling.LANCZOS,
    )
    canvas = Image.new("RGBA", size, (0, 0, 0, 0))
    x = (size[0] - art.width) // 2
    y = size[1] - art.height if align == "bottom" else (size[1] - art.height) // 2
    canvas.paste(art, (x, y))
    return canvas


def mesh_patch(sprite):
    """Return (old, new) raw bytes rebuilding a sprite mesh as a rectangle."""
    if sprite.m_Bones:
        raise ValueError("sprite %r has bones; mesh rebuild unsupported" % sprite.m_Name)
    reader = sprite.object_reader
    raw = reader.get_raw_data()
    rd = sprite.m_RD
    vertex_data = bytes(rd.m_VertexData.m_DataSize)
    index_buffer = bytes(rd.m_IndexBuffer)
    if len(index_buffer) < 12 or len(vertex_data) < 48:
        raise ValueError("unexpected mesh layout for %r" % sprite.m_Name)
    mesh = MeshHandler(rd, reader.version)
    mesh.process()
    verts = mesh.m_Vertices
    xs = [v[0] for v in verts]
    ys = [v[1] for v in verts]
    quad = b"".join(
        struct.pack("<fff", x, y, 0)
        for x, y in [(min(xs), min(ys)), (min(xs), max(ys)), (max(xs), max(ys)), (max(xs), min(ys))]
    )
    if vertex_data[:48] == quad and index_buffer[:12] == QUAD_INDEX:
        return None
    if raw.count(vertex_data) != 1 or raw.count(index_buffer) != 1:
        raise ValueError("mesh data not unique in %r" % sprite.m_Name)
    new = raw.replace(vertex_data, quad + vertex_data[48:])
    new = new.replace(index_buffer, QUAD_INDEX + bytes(len(index_buffer) - 12))
    return raw, new


def mip_layout(width, height, mips, block_bytes):
    """Byte offsets and block grids of every mip level in a Unity texture stream."""
    levels = []
    offset = 0
    w, h = width, height
    for _ in range(mips):
        bw = max(1, (w + 3) // 4)
        bh = max(1, (h + 3) // 4)
        size = bw * bh * block_bytes
        levels.append((w, h, offset, size, bw, bh))
        offset += size
        w = max(1, w // 2)
        h = max(1, h // 2)
    return levels, offset


def splice_stream(original, updated, record, rects):
    """Copy only blocks overlapping painted tiles from updated into original."""
    width, height = record["width"], record["height"]
    block_bytes = BLOCK_BYTES.get(record["format"])
    if block_bytes is None or len(original) != len(updated):
        return updated
    levels, total = mip_layout(width, height, record["mips"], block_bytes)
    if total != len(original):
        return updated
    out = bytearray(original)
    for level, (w, h, _offset, _size, bw, bh) in enumerate(levels):
        for (x, y, rw, rh) in rects:
            divisor = 1 << level
            # Encoder emits texture rows from the bottom. Keep exact level-zero
            # ownership and include the downsampling kernel at reduced levels.
            bleed = 0 if level == 0 else 3
            sx0 = x // divisor - bleed
            sy0 = y // divisor - bleed
            sx1 = math.ceil((x + rw) / divisor) + bleed
            sy1 = math.ceil((y + rh) / divisor) + bleed
            bx0 = max(0, sx0 // 4)
            bx1 = min(bw - 1, (sx1 - 1) // 4)
            by0 = max(0, sy0 // 4)
            by1 = min(bh - 1, (sy1 - 1) // 4)
            if bx1 < bx0 or by1 < by0:
                continue
            row = bw * block_bytes
            for by in range(by0, by1 + 1):
                start = _offset + by * row + bx0 * block_bytes
                end = _offset + by * row + (bx1 + 1) * block_bytes
                out[start:end] = updated[start:end]
    return bytes(out)


def inset_rect(rect, d):
    return (rect[0] + d, rect[1] + d, rect[2] - 2 * d, rect[3] - 2 * d)


def atlas_rect_patch(atlas, old_rect, new_rect):
    """Return (old, new) raw bytes replacing one SpriteAtlasData texture rect."""
    reader = atlas.object_reader
    raw = reader.get_raw_data()
    old = struct.pack("<4f", *[float(v) for v in old_rect])
    new = struct.pack("<4f", *[float(v) for v in new_rect])
    count = raw.count(old)
    if count != 1:
        raise ValueError("atlas rect occurs %d times: %r" % (count, old_rect))
    return raw, raw.replace(old, new)


# --------------------------------------------------------------------------
# sprite index / painting
# --------------------------------------------------------------------------
def sprite_index(env, atlas_names=None):
    index = {}
    for atlas_name, info in ga.atlas_info(env, atlas_names).items():
        for sprite in info["sprites"]:
            if sprite["name"] in index:
                raise KeyError("duplicate sprite name %r" % sprite["name"])
            index[sprite["name"]] = (atlas_name, info, sprite)
    return index


def build_plan(index, artworks, share, page_loader, page_state):
    """Paint tiles, rebuild meshes, produce atlas rect patches.

    Returns (mesh_jobs, atlas_jobs) where jobs are (object_reader, old, new).
    Page state entries collect painted texture rects for the mip splice.
    """
    mesh_jobs = []
    atlas_jobs = []
    if share:
        raise ValueError("Provide each dialogue frame explicitly.")
    occupied = {}
    for name, (_, info, sprite) in index.items():
        rect = sprite["rect"]
        occupied.setdefault(sprite["page"], []).append((name, rect))
    for name in artworks:
        _, info, sprite = index[name]
        actual = sprite["sprite"]
        settings = info["render"][actual.m_RenderDataKey].settingsRaw
        if settings != 67 or actual.m_Bones:
            raise ValueError("Unsupported sprite geometry for " + name)
        x, y, w, h = sprite["rect"]
        for other, (ox, oy, ow, oh) in occupied[sprite["page"]]:
            if other != name and x < ox + ow and ox < x + w and y < oy + oh and oy < y + h:
                raise ValueError("Overlapping atlas rectangles: " + name + " / " + other)

    for name, art in artworks.items():
        if name not in index:
            raise KeyError("sprite %r not found" % name)
        _atlas, info, sprite = index[name]
        page_name = sprite["page"]
        if page_name not in page_state:
            page_state[page_name] = page_loader(info["pages"][page_name])
        state = page_state[page_name]
        rect = sprite["rect"]
        tile = ga.sprite_rect_crop(state["image"], sprite)
        fitted = fit_art(art, tile.size, fill=0.95, mode="height")
        position = (rect[0], state["image"].height - rect[1] - rect[3])
        # Replace the whole tile (not just the opaque part of the fitted art):
        # a masked paste leaves the old artwork visible in letterbox areas.
        state["image"].paste(fitted, position)
        state.setdefault("rects", []).append(rect)
        patch = mesh_patch(sprite["sprite"])
        if patch is not None:
            mesh_jobs.append((sprite["sprite"].object_reader, patch[0], patch[1]))
    return mesh_jobs, atlas_jobs


def slices(archive, begin, end):
    """Yield (block index, block bytes, lo, hi) covering [begin, end)."""
    with archive.path.open("rb") as src:
        for index, (logical, pos, raw, packed, kind) in enumerate(archive.blocks):
            if logical >= end:
                break
            if logical + raw <= begin:
                continue
            src.seek(pos)
            block = ga.unpack_block(src.read(packed), raw, kind)
            yield index, block, max(0, begin - logical), min(end - logical, raw)


def write_range(archive, touched, pos, old, new):
    if len(old) != len(new):
        raise ValueError("range length change")
    consumed = 0
    for index, block, lo, hi in slices(archive, pos, pos + len(old)):
        if block[lo:hi] != old[consumed:consumed + hi - lo]:
            raise ValueError("source bytes differ at range %d" % pos)
        touched.setdefault(index, bytearray(block))[lo:hi] = new[consumed:consumed + hi - lo]
        consumed += hi - lo


def relative_to_data(path):
    parts = Path(path).parts
    return "/".join(parts[parts.index("StreamingAssets"):])


def _file_sha(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def publish_stage(src, bundle, blocks, tail, header_pos, table_pos, start,
                  touched, matched, prefix, destination, patches_dir=None, old_hash=None):
    """Write a reversible UnityFS stage description."""
    from UnityPy.helpers.CompressionHelper import compress_lz4

    entries = []
    records = []
    shift = 0

    def record(pos, old, new):
        width = max(len(old), len(new))
        delta = (int.from_bytes(old, "little") ^ int.from_bytes(new, "little")).to_bytes(width, "little")
        key = prefix + str(pos) + ".z"
        target_dir = Path(patches_dir) if patches_dir else (ga.PKG / "patches")
        target_dir.mkdir(parents=True, exist_ok=True)
        (target_dir / key).write_bytes(zlib.compress(delta, 3))
        records.append([pos, len(old), len(new), sha(old), sha(new), key])

    for index, (logical, pos, raw, packed, flags) in enumerate(blocks):
        if index in touched:
            new = compress_lz4(bytes(touched.pop(index)))
            if len(new) >= raw:
                src_flags = flags & ~63
                new = ga.unpack_block(new, raw, 3)
            else:
                src_flags = (flags & ~63) | 3
            src.seek(pos)
            old = src.read(packed)
            record(pos, old, new)
            shift += len(new) - packed
            packed = len(new)
            flags = src_flags
        entries.append(struct.pack(">IIH", raw, packed, flags))
    info = bytes(16) + struct.pack(">I", len(entries)) + b"".join(entries) + tail
    packedinfo = compress_lz4(info)
    src.seek(0)
    oldheader = src.read(start)
    newstart = (table_pos + len(packedinfo) + 15) // 16 * 16
    newsize = bundle.stat().st_size + newstart - start + shift
    header = bytearray(oldheader[:table_pos])
    struct.pack_into(">QIII", header, header_pos, newsize, len(packedinfo), len(info), 579)
    newheader = (header + packedinfo).ljust(newstart, b"\0")
    record(0, oldheader, newheader)
    original = old_hash or _file_sha(bundle)
    result = {"file": relative_to_data(bundle), "old": original,
              "regions": sorted(records), "assets": matched}
    Path(destination).write_text(json.dumps(result))
    return result


# --------------------------------------------------------------------------
# main bundle stage builder
# --------------------------------------------------------------------------
def build_bundle_stage(bundle_path, artworks, stage_path, prefix, atlas_names=None,
                       share=None, patches_dir=None, old_hash=None):
    bundle_path = Path(bundle_path)
    archive = ga.Archive(bundle_path)
    env = archive.env()
    index = sprite_index(env, atlas_names)
    pages = {}
    page_state = {}
    records = {}

    def loader(texture):
        record = ga.texture_record(texture)
        pos = archive.nodes[record["node"]][0] + record["offset"]
        raw = archive.read(pos, pos + record["size"])
        image = ga.decode_bytes(raw, record)
        state = {"image": image, "record": record, "pos": pos, "old": raw}
        records[record["name"]] = state
        return state

    mesh_jobs, atlas_jobs = build_plan(index, artworks, share, loader, page_state)
    touched = {}
    assets = []
    cab_start = archive.nodes[archive.cab_name()][0]
    for reader, old, new in mesh_jobs + atlas_jobs:
        pos = cab_start + reader.byte_start
        write_range(archive, touched, pos, old, new)
        assets.append([reader.peek_name() or "", reader.path_id, sha(new), pos, len(new)])
    for page_name, state in records.items():
        record = state["record"]
        updated = ga.encode_texture(state["image"], record)
        new = splice_stream(state["old"], updated, record, state.get("rects", []))
        if new == state["old"]:
            continue
        write_range(archive, touched, state["pos"], state["old"], new)
        assets.append([page_name, record["reader"].path_id, sha(new), state["pos"], len(new)])
    with bundle_path.open("rb") as src:
        blocks, nodes, tail, header_pos, table_pos, data_start = layout(src)
        publish_stage(src, bundle_path, blocks, tail, header_pos, table_pos, data_start,
                      touched, assets, prefix, Path(stage_path), patches_dir, old_hash)
    return json.loads(Path(stage_path).read_text())


# --------------------------------------------------------------------------
# top-level .assets patch builder
# --------------------------------------------------------------------------
class AssetsFile:
    """Texture / sprite access for one serialized file inside the data directory."""

    def __init__(self, data_root, name, atlas_names=None):
        self.root = Path(data_root)
        self.name = name
        self.env = UnityPy.load(str(self.root / name))
        self.index = sprite_index(self.env, atlas_names)

    def loader(self, texture):
        record = ga.texture_record(texture)
        with (self.root / record["stream"]).open("rb") as src:
            src.seek(record["offset"])
            raw = src.read(record["size"])
        image = ga.decode_bytes(raw, record)
        return {"image": image, "record": record, "pos": record["offset"], "old": raw}

    def build(self, artworks, payload_dir, manifest, legacy, share=None):
        page_state = {}
        mesh_jobs, atlas_jobs = build_plan(self.index, artworks, share, self.loader, page_state)
        payload_dir = Path(payload_dir)
        rows = []
        for reader, old, new in mesh_jobs + atlas_jobs:
            rows.append((reader.peek_name() or "", self.name, reader.byte_start, old, new))
        for page_name, state in page_state.items():
            record = state["record"]
            updated = ga.encode_texture(state["image"], record)
            new = splice_stream(state["old"], updated, record, state.get("rects", []))
            rows.append((page_name, record["stream"], record["offset"], state["old"], new))
        rows = [row for row in rows if row[3] != row[4]]
        history_file = payload_dir / "legacy_versions.json"
        history = json.loads(history_file.read_text()) if history_file.exists() else {}
        for name, file_name, offset, old, new in rows:
            if len(old) != len(new):
                raise ValueError("invalid patch row for %s" % name)
            key = "%s-%d.z" % (Path(file_name).stem, offset)
            existing = next((row for row in manifest if row[1] == file_name and row[2] == offset), None)
            original = old
            if existing is not None:
                previous = zlib.decompress((payload_dir / "patches" / existing[6]).read_bytes())
                original = bytes(a ^ b for a, b in zip(old, previous))
                if sha(original) != existing[4]:
                    raise ValueError("legacy reconstruction failed for %s" % name)
                key = existing[6]
                historical = "legacy-" + existing[5][:16] + "-" + key
                shutil.copyfile(payload_dir / "patches" / key, payload_dir / "patches" / historical)
                history.setdefault(key, {})[existing[5]] = historical
            (payload_dir / "patches" / key).write_bytes(
                zlib.compress(bytes(a ^ b for a, b in zip(original, new)), 3))
            if existing is None:
                manifest.append([name, file_name, offset, len(original), sha(original), sha(new), key])
            else:
                existing[0] = name
                existing[3] = len(original)
                existing[4] = sha(original)
                existing[5] = sha(new)
        history_file.write_text(json.dumps(history))
        return rows


def save_payload(payload_dir, manifest, legacy):
    payload_dir = Path(payload_dir)
    (payload_dir / "manifest.json").write_text(json.dumps(manifest))
    (payload_dir / "legacy.json").write_text(json.dumps(legacy))


def apply_rows(data_root, manifest, rows, restore=False):
    """Apply manifest rows (or reverse them) to a game data copy in place."""
    data_root = Path(data_root)
    groups = {}
    for name, file_name, offset, old, new in rows:
        groups.setdefault(file_name, []).append((offset, old, new))
    applied = 0
    for file_name, items in groups.items():
        path = data_root / file_name
        with path.open("r+b") as stream:
            for offset, old, new in items:
                stream.seek(offset)
                current = stream.read(len(old))
                source, target = (new, old) if restore else (old, new)
                if current != source:
                    raise ValueError("unexpected current bytes at %s:%d" % (file_name, offset))
                stream.seek(offset)
                stream.write(target)
                applied += 1
    return applied