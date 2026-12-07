"""Paint full-body dialogue artwork into sprite atlases and publish patches.

Dialogue sprites are tight-packed atlas sprites without bones.  Unity derives
sprite texcoords from mesh vertex positions relative to the sprite texture
rect, therefore replacing the triangle pair with a rectangle spanning the
original logical bounds is enough to display a redrawn full-tile illustration
without touching the atlas layout.  This module paints new art into page
tiles, rebuilds the rectangles, and writes either a reversible UnityFS stage
(main bundle) or top-level .assets patch rows (sharedassets/resources copies).
"""
from __future__ import annotations

import hashlib
import json
import shutil
import struct
from pathlib import Path

import UnityPy
from PIL import Image
from UnityPy.helpers.MeshHelper import MeshHandler

import guild_assets as ga
from bundle_art import layout, publish, sha

QUAD_INDEX = struct.pack("<6H", 0, 1, 2, 0, 2, 3)


# --------------------------------------------------------------------------
# geometry helpers
# --------------------------------------------------------------------------
def fit_art(art, size, fill=1.0, align="bottom"):
    """Scale art into size (optionally shrink) and centre it on a transparent tile."""
    if art.mode != "RGBA":
        art = art.convert("RGBA")
    target = (max(1, round(size[0] * fill)), max(1, round(size[1] * fill)))
    scale = min(target[0] / art.width, target[1] / art.height)
    art = art.resize(
        (max(1, round(art.width * scale)), max(1, round(art.height * scale))),
        Image.Resampling.LANCZOS,
    )
    canvas = Image.new("RGBA", size, (0, 0, 0, 0))
    x = (size[0] - art.width) // 2
    y = size[1] - art.height if align == "bottom" else (size[1] - art.height) // 2
    canvas.paste(art, (x, y), art)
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


# --------------------------------------------------------------------------
# sprite lookup / painting
# --------------------------------------------------------------------------
def sprite_index(env, atlas_names=None):
    index = {}
    for atlas_name, info in ga.atlas_info(env, atlas_names).items():
        for sprite in info["sprites"]:
            if sprite["name"] in index:
                raise KeyError("duplicate sprite name %r" % sprite["name"])
            index[sprite["name"]] = (atlas_name, info, sprite)
    return index


def paint_tiles(index, artworks, page_loader, page_state):
    """Paint artworks into page images; returns list of mesh patch jobs."""
    mesh_jobs = []
    for name, art in artworks.items():
        if name not in index:
            raise KeyError("sprite %r not found" % name)
        _atlas, info, sprite = index[name]
        page_name = sprite["page"]
        if page_name not in page_state:
            texture = info["pages"][page_name]
            page_state[page_name] = page_loader(texture)
        state = page_state[page_name]
        rect = sprite["rect"]
        tile = ga.sprite_rect_crop(state["image"], sprite)
        fitted = fit_art(art, tile.size)
        state["image"].paste(fitted, (rect[0], state["image"].height - rect[1] - rect[3]), fitted)
        patch = mesh_patch(sprite["sprite"])
        if patch is not None:
            mesh_jobs.append((sprite["sprite"], patch[0], patch[1]))
    return mesh_jobs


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


# --------------------------------------------------------------------------
# main bundle stage builder
# --------------------------------------------------------------------------
def relative_to_data(path):
    """Bundle path relative to the Unity data directory."""
    parts = Path(path).parts
    index = parts.index("StreamingAssets")
    return "/".join(parts[index:])


def publish_stage(src, bundle, blocks, tail, header_pos, table_pos, start,
                  touched, matched, prefix, destination, patches_dir=None):
    """Write a reversible UnityFS stage description (copy of bundle_art.publish)."""
    import zlib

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
    original = hashlib.sha256(bundle.read_bytes()).hexdigest() if bundle.stat().st_size < 64 * 1024 * 1024 else _file_sha(bundle)
    result = {"file": relative_to_data(bundle), "old": original,
              "regions": sorted(records), "assets": matched}
    Path(destination).write_text(json.dumps(result))
    return result


def _file_sha(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_bundle_stage(bundle_path, artworks, stage_path, prefix, atlas_names=None,
                       patches_dir=None):
    bundle_path = Path(bundle_path)
    archive = ga.Archive(bundle_path)
    env = archive.env()
    index = sprite_index(env, atlas_names)
    pages = {}
    cache = {}
    records = {}

    def loader(texture):
        record = ga.texture_record(texture)
        pos = archive.nodes[record["node"]][0] + record["offset"]
        raw = archive.read(pos, pos + record["size"])
        image = ga.decode_bytes(raw, record)
        state = {"image": image, "record": record, "pos": pos, "old": raw}
        records[record["name"]] = state
        return state

    meshes = paint_tiles(index, artworks, loader, pages)
    touched = {}
    assets = []
    for sprite, old, new in meshes:
        reader = sprite.object_reader
        pos = archive.nodes[archive.cab_name()][0] + reader.byte_start
        write_range(archive, touched, pos, old, new)
        assets.append([sprite.m_Name + "_mesh", reader.path_id, sha(new), pos, len(new)])
    for page_name, state in records.items():
        record = state["record"]
        new = ga.encode_texture(state["image"], record)
        write_range(archive, touched, state["pos"], state["old"], new)
        assets.append([page_name, record["reader"].path_id, sha(new), state["pos"], len(new)])
    with bundle_path.open("rb") as src:
        blocks, nodes, tail, header_pos, table_pos, data_start = layout(src)
        publish_stage(src, bundle_path, blocks, tail, header_pos, table_pos, data_start,
                      touched, assets, prefix, Path(stage_path), patches_dir)
    return json.loads(Path(stage_path).read_text())


# --------------------------------------------------------------------------
# top-level .assets patch builder
# --------------------------------------------------------------------------
class AssetsFile:
    """Texture access for one serialized file inside the data directory."""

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

    def build(self, artworks, payload_dir, manifest, legacy):
        pages = {}
        meshes = paint_tiles(self.index, artworks, self.loader, pages)
        payload_dir = Path(payload_dir)
        rows = []
        for sprite, old, new in meshes:
            reader = sprite.object_reader
            rows.append((sprite.m_Name + "_mesh", self.name, reader.byte_start, old, new))
        for page_name, state in pages.items():
            record = state["record"]
            new = ga.encode_texture(state["image"], record)
            rows.append((page_name, record["stream"], record["offset"], state["old"], new))
        for name, file_name, offset, old, new in rows:
            if len(old) != len(new) or old == new:
                raise ValueError("invalid patch row for %s" % name)
            key = "%s-%d.z" % (Path(file_name).stem, offset)
            patch_file = payload_dir / "patches" / key
            existing = next((row for row in manifest if row[1] == file_name and row[2] == offset), None)
            original = old
            if existing is not None:
                current_patch = (payload_dir / "patches" / existing[6]).read_bytes()
                import zlib

                original = bytes(
                    a ^ b for a, b in zip(old, zlib.decompress(current_patch))
                )
                if sha(original) != existing[4]:
                    raise ValueError("legacy reconstruction failed for %s" % name)
                legacy[existing[6]] = existing[5]
                shutil.copy(payload_dir / "patches" / existing[6],
                            payload_dir / "patches" / ("legacy-" + existing[6]))
            if existing is None:
                import zlib

                delta = bytes(a ^ b for a, b in zip(old, new))
                patch_file.write_bytes(zlib.compress(delta, 3))
                manifest.append([name, file_name, offset, len(old), sha(old), sha(new), key])
            else:
                import zlib

                delta = bytes(a ^ b for a, b in zip(original, new))
                patch_file.write_bytes(zlib.compress(delta, 3))
                existing[0] = name
                existing[3] = len(original)
                existing[4] = sha(original)
                existing[5] = sha(new)
        return rows


def save_payload(payload_dir, manifest, legacy):
    payload_dir = Path(payload_dir)
    (payload_dir / "manifest.json").write_text(json.dumps(manifest))
    (payload_dir / "legacy.json").write_text(json.dumps(legacy))