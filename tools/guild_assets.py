"""Streaming reader and writer for Our Adventurer Guild Unity assets.

The main Addressables bundle is 710 MB and must not be loaded whole; the
metadata CAB is 430 MB and the .resS node 3.1 GB.  This module exposes the
block table so callers can read or patch byte ranges, and wraps the common
Texture2D / Sprite / SpriteAtlas queries used by the artwork pipeline.

UnityPy 1.25.4 notes: Environment.objects yields ObjectReader instances
(.read() -> typed class, .version, .path_id, .peek_name()); PPtr deref
returns the typed class directly.
"""
from __future__ import annotations

import hashlib
import io
import struct
from pathlib import Path

import UnityPy
from PIL import Image
from UnityPy.export.Texture2DConverter import image_to_texture2d, parse_image_data
from UnityPy.helpers.CompressionHelper import compress_lz4, decompress_lz4

ROOT = Path(__file__).resolve().parents[1]
GAME = ROOT.parent
DATA = GAME / "Our Adventuring Guild_Data"
PKG = ROOT / "tools" / "payload"
BUNDLE_GLOB = "StreamingAssets/aa/StandaloneWindows64/defaultlocalgroup_assets_all*.bundle"
DLC_GLOB = "StreamingAssets/aa/StandaloneWindows64/dlc_package_assets_all*.bundle"

sha = lambda blob: hashlib.sha256(blob).hexdigest()


def cstring(stream):
    value = bytearray()
    while True:
        char = stream.read(1)
        if char == b"\0":
            return value.decode()
        if not char:
            raise EOFError()
        value.extend(char)


def unpack_block(data, size, flags):
    mode = flags & 63
    if mode == 0:
        result = data
    elif mode in (2, 3):
        result = decompress_lz4(data, size)
    else:
        raise ValueError("Unsupported block compression %d" % mode)
    if len(result) != size:
        raise IOError("Wrong block size")
    return result


def main_bundle(data=None):
    return next(Path(data or DATA).glob(BUNDLE_GLOB))


def dlc_bundle(data=None):
    return next(Path(data or DATA).glob(DLC_GLOB))


class Archive:
    """A UnityFS archive with random access to decompressed byte ranges."""

    def __init__(self, path):
        self.path = Path(path)
        with self.path.open("rb") as src:
            self._parse(src)
        self._env = None

    def _parse(self, src):
        if cstring(src) != "UnityFS":
            raise ValueError("Not a UnityFS archive")
        self.version = struct.unpack(">I", src.read(4))[0]
        cstring(src)
        cstring(src)
        self.header_end = src.tell()
        size, packed, raw, self.flags = struct.unpack(">QIII", src.read(20))
        if self.version >= 7:
            src.seek(-src.tell() % 16, 1)
        self.table_start = src.tell()
        if self.flags & 128:
            src.seek(-packed, 2)
        info = io.BytesIO(unpack_block(src.read(packed), raw, self.flags))
        if self.flags & 512:
            src.seek(-src.tell() % 16, 1)
        self.data_start = src.tell()
        info.seek(16)
        count = struct.unpack(">I", info.read(4))[0]
        entries = [struct.unpack(">IIH", info.read(10)) for _ in range(count)]
        self.tail = info.read()
        nodeinfo = io.BytesIO(self.tail)
        count = struct.unpack(">I", nodeinfo.read(4))[0]
        self.nodes = {}
        for _ in range(count):
            offset, length, _mode = struct.unpack(">QQI", nodeinfo.read(20))
            self.nodes[cstring(nodeinfo)] = (offset, length)
        self.blocks = []
        logical = 0
        physical = self.data_start
        for raw_size, packed_size, kind in entries:
            self.blocks.append((logical, physical, raw_size, packed_size, kind))
            logical += raw_size
            physical += packed_size
        self.total = size

    # ---- reading -----------------------------------------------------
    def read(self, begin, end):
        """Return decompressed bytes for [begin, end) of the logical data."""
        out = bytearray()
        with self.path.open("rb") as src:
            for logical, pos, raw, packed, kind in self.blocks:
                if logical >= end:
                    break
                if logical + raw <= begin:
                    continue
                src.seek(pos)
                block = unpack_block(src.read(packed), raw, kind)
                out += block[max(0, begin - logical):min(raw, end - logical)]
        if len(out) != end - begin:
            raise IOError("Short read from %s" % self.path.name)
        return bytes(out)

    def node_bytes(self, name):
        offset, length = self.nodes[name]
        return self.read(offset, offset + length)

    def cab_name(self):
        return next(name for name in self.nodes if "." not in name)

    def env(self):
        if self._env is None:
            self._env = UnityPy.load(self.node_bytes(self.cab_name()))
        return self._env

    def object_by_id(self, path_id):
        for obj in self.env().objects:
            if obj.path_id == path_id:
                return obj
        raise KeyError(path_id)


def texture_record(tex):
    """Location metadata for a Texture2D (typed object or ObjectReader)."""
    reader = tex if hasattr(tex, "read") else tex.object_reader
    value = tex if not hasattr(tex, "read") else tex.read()
    stream = value.m_StreamData
    if not stream or not stream.path:
        raise ValueError("Texture2D %r has no external stream data" % value.m_Name)
    node = stream.path.rsplit("/", 1)[-1]
    return {
        "name": value.m_Name,
        "tex": value,
        "reader": reader,
        "width": value.m_Width,
        "height": value.m_Height,
        "format": int(value.m_TextureFormat),
        "mips": value.m_MipCount,
        "stream": stream.path,
        "node": node,
        "offset": stream.offset,
        "size": stream.size,
        "version": reader.version,
    }


def decode_bytes(raw, record):
    return parse_image_data(
        raw, record["width"], record["height"], record["format"], record["version"], 0, None, True
    )


def encode_texture(image, record):
    """Encode an image (RGBA or RGB) at the original format and mip count."""
    img = image
    parts = []
    for _ in range(record["mips"]):
        block, fmt = image_to_texture2d(img, record["format"])
        assert int(fmt) == record["format"]
        parts.append(block)
        img = img.resize(
            (max(1, img.width // 2), max(1, img.height // 2)), Image.Resampling.LANCZOS
        )
    out = b"".join(parts)
    if len(out) != record["size"]:
        raise ValueError("Encoded length %d != stream size %d" % (len(out), record["size"]))
    return out


def read_texture(archive, tex, cache=None):
    """Decode a Texture2D from its external stream; returns (image, record)."""
    record = texture_record(tex)
    key = (record["node"], record["offset"], record["size"])
    if cache is not None and key in cache:
        return cache[key], record
    pos = archive.nodes[record["node"]][0] + record["offset"]
    raw = archive.read(pos, pos + record["size"])
    image = decode_bytes(raw, record)
    if cache is not None:
        cache[key] = image
    return image, record


def atlas_info(env, names=None):
    """Map atlas name -> {pages: {tex name: tex}, sprites: [...]}."""
    result = {}
    for obj in env.objects:
        if obj.type.name != "SpriteAtlas":
            continue
        atlas = obj.read()
        name = atlas.m_Name
        if names is not None and name not in names:
            continue
        render = dict(atlas.m_RenderDataMap)
        info = {"obj": obj, "atlas": atlas, "render": render, "sprites": [], "pages": {}}
        for ptr in atlas.m_PackedSprites:
            sprite = ptr.deref_parse_as_object()
            if sprite is None:
                continue
            rd = render.get(sprite.m_RenderDataKey)
            if rd is None:
                continue
            tex = rd.texture.deref_parse_as_object() if rd.texture else None
            page = tex.m_Name if tex else None
            if page and page not in info["pages"]:
                info["pages"][page] = tex
            rect = rd.textureRect
            info["sprites"].append(
                {
                    "name": sprite.m_Name,
                    "sprite": sprite,
                    "page": page,
                    "rect": (round(rect.x), round(rect.y), round(rect.width), round(rect.height)),
                    "pivot": (sprite.m_Pivot.x, sprite.m_Pivot.y),
                    "ppu": sprite.m_PixelsToUnits,
                    "bones": list(sprite.m_Bones or []),
                }
            )
        result[name] = info
    return result


def sprite_image(sprite_entry, cache=None):
    """Render one Sprite to an RGBA PIL image."""
    sprite = sprite_entry["sprite"]
    key = id(sprite)
    if cache is not None and key in cache:
        return cache[key]
    image = sprite.image
    if cache is not None:
        cache[key] = image
    return image

def sprite_rect_crop(page_image, entry):
    """Crop a sprite's textureRect from a decoded atlas page (top-down image)."""
    x, y, w, h = entry["rect"]
    top = page_image.height - y - h
    return page_image.crop((x, top, x + w, top + h))


def sprite_mesh_bounds(sprite):
    """Logical bounds (pixels) of a sprite mesh, or None when it has bones."""
    from UnityPy.helpers.MeshHelper import MeshHandler

    if sprite.m_Bones:
        return None
    mesh = MeshHandler(sprite.m_RD, sprite.object_reader.version)
    mesh.process()
    verts = mesh.m_Vertices
    if not verts:
        return None
    xs = [v[0] for v in verts]
    ys = [v[1] for v in verts]
    ppu = sprite.m_PixelsToUnits
    return (min(xs) * ppu, min(ys) * ppu, max(xs) * ppu, max(ys) * ppu)


def page_metadata(tex):
    """Serialisable size/format record for a Texture2D atlas page."""
    return {
        "width": tex.m_Width,
        "height": tex.m_Height,
        "format": int(tex.m_TextureFormat),
        "mips": tex.m_MipCount,
    }


def sprite_metadata(entry):
    """Serialisable record for one sprite of an atlas record."""
    return {
        "name": entry["name"],
        "page": entry["page"],
        "rect": list(entry["rect"]),
        "pivot": [round(float(entry["pivot"][0]), 4), round(float(entry["pivot"][1]), 4)],
        "ppu": entry["ppu"],
        "bones": len(entry["bones"]),
        "settings": int(entry.get("settings", 0)),
    }


def atlas_records(env, names=None):
    """All SpriteAtlas objects as records, keeping duplicate object names.

    atlas_info() collapses atlases that share m_Name (resources.assets ships two
    different ClassesSpriteAtlas objects); this list form keeps the path_id so
    callers can tell them apart.  Page textures are typed Texture2D objects and
    sprites keep the Sprite object for optional mesh inspection.
    """
    records = []
    for obj in env.objects:
        if obj.type.name != "SpriteAtlas":
            continue
        atlas = obj.read()
        name = atlas.m_Name
        if names is not None and name not in names:
            continue
        render = dict(atlas.m_RenderDataMap)
        record = {
            "name": name,
            "path_id": obj.path_id,
            "object_reader": obj,
            "atlas": atlas,
            "render": render,
            "pages": {},
            "sprites": [],
        }
        for ptr in atlas.m_PackedSprites:
            sprite = ptr.deref_parse_as_object()
            if sprite is None:
                continue
            rd = render.get(sprite.m_RenderDataKey)
            if rd is None:
                continue
            tex = rd.texture.deref_parse_as_object() if rd.texture else None
            page = tex.m_Name if tex else None
            if page and page not in record["pages"]:
                record["pages"][page] = tex
            rect = rd.textureRect
            record["sprites"].append(
                {
                    "name": sprite.m_Name,
                    "sprite": sprite,
                    "page": page,
                    "rect": (round(rect.x), round(rect.y), round(rect.width), round(rect.height)),
                    "pivot": (sprite.m_Pivot.x, sprite.m_Pivot.y),
                    "ppu": sprite.m_PixelsToUnits,
                    "bones": list(sprite.m_Bones or []),
                    "settings": int(rd.settingsRaw),
                }
            )
        records.append(record)
    return records

