"""Reusable build library for Guild Repaint artwork batches.

The installer consumes two reversible formats; both are produced here:

* top-level patches: one byte range inside a serialized .assets or .resS
  file, stored as a manifest row plus a zlib(XOR(original, new)) delta;
* UnityFS stage patches: one append-only stage of the bundle chain, described
  by the whole-file old/new hashes, the changed block regions and the
  readback assets.

Every builder verifies itself before returning: it applies the deltas it just
wrote, hashes the result, reads the patched objects back and reverses the
delta to the input hash.  Nothing downstream needs to trust a builder.

Typical use (batch code):

    import build_lib as lib
    lib.update_texture("F:/dsh-tmp/guild-clean", "GeneralButtonV4", image,
                       payload="F:/dsh-tmp/work/payload")

    spec = lib.build_bundle_stage(bundle_path, relative_file,
                                  [{"name": "Tree02", "image": "new.png"}],
                                  patches_dir, prefix="batch-v6-")
"""
import hashlib
import json
import struct
import tempfile
import zlib
from pathlib import Path

import UnityPy
from PIL import Image
from UnityPy.helpers.CompressionHelper import compress_lz4
from UnityPy.helpers.MeshHelper import MeshHandler

import guild_assets
from bundle_install import rebuild_bundle

REPO = Path(__file__).resolve().parents[1]
GAME = REPO.parent
DEFAULT_PAYLOAD = REPO / "tools" / "payload"
DEFAULT_BASE_INDEX = REPO / "Handoff" / "base-assets.csv"
DATA_DIR_NAME = "Our Adventuring Guild_Data"
BUNDLE_GLOB = "StreamingAssets/aa/StandaloneWindows64/defaultlocalgroup_assets_all*.bundle"

_ENV_CACHE = {}


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def sha_file(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def xor_bytes(old, new):
    """XOR two byte strings, zero-padding to the longer one."""
    width = max(len(old), len(new))
    return (int.from_bytes(old, "little") ^ int.from_bytes(new, "little")).to_bytes(width, "little")


# --------------------------------------------------------------------------
# paths and small helpers


def data_dir(game):
    path = Path(game)
    if (path / DATA_DIR_NAME).is_dir():
        return path / DATA_DIR_NAME
    if path.name == DATA_DIR_NAME:
        return path
    raise ValueError("不是游戏根目录或 Data 目录: %s" % path)


def find_bundle(game, explicit=None):
    if explicit:
        path = Path(explicit)
        if not path.is_file():
            raise FileNotFoundError(path)
        return path
    data = data_dir(game)
    found = sorted(data.glob(BUNDLE_GLOB))
    if len(found) != 1:
        raise ValueError("找不到唯一的 Addressables 主包: %s" % [p.name for p in found])
    return found[0]


def load_image(source, size=None):
    if isinstance(source, Image.Image):
        image = source.copy()
    else:
        image = Image.open(source)
        image.load()
    if image.mode not in ("RGBA", "RGB"):
        image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
    if size is not None and image.size != size:
        image = image.resize(size, Image.Resampling.LANCZOS)
    return image


def assets_env(path):
    key = str(Path(path).resolve())
    if key not in _ENV_CACHE:
        _ENV_CACHE[key] = UnityPy.load(str(path))
    return _ENV_CACHE[key]


def base_assets_index(csv_path=DEFAULT_BASE_INDEX):
    import csv

    csv_path = Path(csv_path)
    if not csv_path.is_file():
        return {}
    index = {}
    with csv_path.open(newline="", encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            index.setdefault(row["name"], []).append(row)
    return index


def _resolve_data_file(data, relative):
    candidate = Path(data) / relative
    if candidate.is_file():
        return candidate
    return Path(data) / Path(relative).name


# --------------------------------------------------------------------------
# top-level Texture2D patches (manifest.json + legacy.json + patches)


def find_top_texture(clean_game, name, assets_file=None, path_id=None, index=None):
    """Locate a top-level Texture2D in a clean data directory.

    Returns the manifest location (file, offset, size), the decode record
    (format, width, height, mips) and the original serialized bytes.
    """
    data = data_dir(clean_game)
    candidates = []
    if assets_file and path_id is not None:
        candidates.append((assets_file, int(path_id)))
    else:
        index = base_assets_index() if index is None else index
        for row in index.get(name, []):
            if row.get("type") != "Texture2D":
                continue
            try:
                candidates.append((row["file"], int(row["path_id"])))
            except (KeyError, ValueError):
                continue
        if not candidates:
            for path in sorted(data.glob("*.assets")):
                env = assets_env(path)
                for obj in env.objects:
                    if obj.type.name == "Texture2D" and obj.peek_name() == name:
                        candidates.append((path.name, obj.path_id))
                        break
                if candidates:
                    break
    problems = []
    for filename, identifier in candidates:
        path = data / filename
        if not path.is_file():
            problems.append("%s 不存在" % path)
            continue
        env = assets_env(path)
        obj = next((o for o in env.objects if o.path_id == identifier), None)
        if obj is None or obj.type.name != "Texture2D":
            problems.append("%s#%d 不是 Texture2D" % (filename, identifier))
            continue
        if obj.peek_name() != name:
            problems.append("%s#%d 名字为 %r" % (filename, identifier, obj.peek_name()))
            continue
        try:
            record = guild_assets.texture_record(obj)
        except ValueError as err:
            problems.append("%s#%d: %s" % (filename, identifier, err))
            continue
        raw_path = _resolve_data_file(data, record["stream"])
        if not raw_path.is_file():
            problems.append("纹理流文件不存在: %s" % raw_path)
            continue
        with raw_path.open("rb") as stream:
            stream.seek(record["offset"])
            raw = stream.read(record["size"])
        if len(raw) != record["size"]:
            problems.append("%s#%d 读取不完整" % (filename, identifier))
            continue
        return {
            "name": name,
            "assets_file": filename,
            "path_id": identifier,
            "file": record["stream"],
            "offset": record["offset"],
            "size": record["size"],
            "record": record,
            "raw": raw,
        }
    raise KeyError("找不到顶层 Texture2D %r: %s" % (name, "; ".join(problems) or "未登记"))


def _manifest_rows(payload):
    path = Path(payload) / "manifest.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []


def _save_manifest(payload, rows):
    (Path(payload) / "manifest.json").write_text(json.dumps(rows), encoding="utf-8")


def _load_legacy(payload):
    path = Path(payload) / "legacy.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _new_key(patches, stem, identifier):
    key = "%s-%s.z" % (stem, identifier)
    counter = 1
    while (Path(patches) / key).exists():
        key = "%s-%s-%d.z" % (stem, identifier, counter)
        counter += 1
    return key


def update_texture(clean_game, name, image, payload=None, assets_file=None,
                   path_id=None, resize=False, key_stem=None):
    """Encode one top-level texture and add/update its reversible manifest row.

    The image keeps the original width/height, texture format and mip count, so
    the encoded stream has exactly the original byte length.  Updating a region
    that already shipped writes a legacy-<key> delta first, keeping the upgrade
    path for players who still have the previous release installed.
    """
    payload = Path(payload or DEFAULT_PAYLOAD)
    patches = payload / "patches"
    patches.mkdir(parents=True, exist_ok=True)
    found = find_top_texture(clean_game, name, assets_file, path_id)
    record = found["record"]
    expected = (record["width"], record["height"])
    image = load_image(image, None if resize else expected)
    if image.size != expected:
        if not resize:
            raise ValueError("图像尺寸 %s 与原纹理 %s 不同（需要缩放请传 resize=True）" % (image.size, expected))
        image = image.resize(expected, Image.Resampling.LANCZOS)
    new_raw = guild_assets.encode_texture(image, record)
    if len(new_raw) != record["size"]:
        raise ValueError("编码长度 %d 与原流长度 %d 不同" % (len(new_raw), record["size"]))
    old_raw = found["raw"]
    old_sha, new_sha = sha(old_raw), sha(new_raw)
    file, offset, size = found["file"], found["offset"], found["size"]
    manifest = _manifest_rows(payload)
    legacy = _load_legacy(payload)
    matches = [row for row in manifest
               if row[0] == name and row[1] == file and int(row[2]) == offset and int(row[3]) == size]
    if len(matches) > 1:
        raise ValueError("manifest 中该区域重复登记: %s" % name)
    created = not matches
    if matches:
        row = matches[0]
        if row[4] != old_sha:
            raise ValueError("manifest 原哈希与干净副本不一致: %s" % name)
        key = row[6]
    else:
        for other in manifest:
            if other[1] != file:
                continue
            begin = int(other[2])
            if begin < offset + size and offset < begin + int(other[3]):
                raise ValueError("新区域与已有 manifest 区域重叠: %s" % other[0])
        stem = key_stem or Path(file).name.split(".")[0]
        key = _new_key(patches, stem, found["path_id"])
        row = [name, file, offset, size, old_sha, new_sha, key]
        manifest.append(row)
    if matches and row[5] == new_sha:
        return {"status": "unchanged", "name": name, "key": key,
                "old": old_sha, "new": new_sha, "manifest_rows": len(manifest)}
    patch_path = patches / key
    if patch_path.is_file() and key not in legacy:
        previous = zlib.decompress(patch_path.read_bytes())
        if len(previous) != size:
            raise ValueError("旧补丁长度异常: %s" % key)
        previous_new = xor_bytes(old_raw, previous)
        if sha(previous_new) != row[5]:
            raise ValueError("旧补丁与 manifest 旧版新哈希不一致: %s" % key)
        legacy[key] = row[5]
        (patches / ("legacy-" + key)).write_bytes(patch_path.read_bytes())
    delta = xor_bytes(old_raw, new_raw)
    if len(delta) != size:
        raise ValueError("增量长度异常")
    patch_path.write_bytes(zlib.compress(delta, 3))
    row[4] = old_sha
    row[5] = new_sha
    _save_manifest(payload, manifest)
    (payload / "legacy.json").write_text(json.dumps(legacy), encoding="utf-8")
    result = {
        "status": "updated",
        "name": name,
        "file": file,
        "offset": offset,
        "size": size,
        "path_id": found["path_id"],
        "key": key,
        "old": old_sha,
        "new": new_sha,
        "created": created,
        "legacy": key in legacy,
        "manifest_rows": len(manifest),
    }
    result["verification"] = verify_texture_patch(payload, name, clean_game,
                                                  assets_file, found["path_id"])
    return result


def verify_texture_patch(payload, name, clean_game, assets_file=None, path_id=None):
    """Check forward, reverse and legacy-upgrade arithmetic of one row."""
    payload = Path(payload)
    patches = payload / "patches"
    manifest = _manifest_rows(payload)
    legacy = _load_legacy(payload)
    matches = [row for row in manifest if row[0] == name]
    if len(matches) != 1:
        raise ValueError("manifest 中 %r 命中 %d 行" % (name, len(matches)))
    row = matches[0]
    name, file, offset, size, old_sha, new_sha, key = row[0], row[1], int(row[2]), int(row[3]), row[4], row[5], row[6]
    found = find_top_texture(clean_game, name, assets_file, path_id)
    if found["file"] != file or found["offset"] != offset or found["size"] != size:
        raise ValueError("manifest 位置与干净副本不一致: %s" % name)
    original = found["raw"]
    if sha(original) != old_sha:
        raise ValueError("manifest 原哈希不符: %s" % name)
    delta = zlib.decompress((patches / key).read_bytes())
    if len(delta) != size:
        raise ValueError("增量长度异常: %s" % key)
    new_bytes = xor_bytes(original, delta)
    if sha(new_bytes) != new_sha:
        raise ValueError("正向新哈希不符: %s" % name)
    if xor_bytes(new_bytes, delta) != original:
        raise ValueError("反向还原不符: %s" % name)
    report = {"name": name, "key": key, "size": size, "old": old_sha, "new": new_sha, "legacy": None}
    legacy_file = patches / ("legacy-" + key)
    if key in legacy or legacy_file.is_file():
        if key not in legacy:
            raise ValueError("存在 legacy 补丁但 legacy.json 没有登记: %s" % key)
        legacy_delta = zlib.decompress(legacy_file.read_bytes())
        previous_new = xor_bytes(original, legacy_delta)
        if sha(previous_new) != legacy[key]:
            raise ValueError("legacy 旧版新哈希不符: %s" % key)
        restored = xor_bytes(previous_new, legacy_delta)
        if sha(restored) != old_sha:
            raise ValueError("legacy 升级路径还原不符: %s" % key)
        report["legacy"] = legacy[key]
    return report


# --------------------------------------------------------------------------
# UnityFS stage building


def _object_index(env, want_sprites=False):
    textures = {}
    sprites = {}
    for obj in env.objects:
        kind = obj.type.name
        if kind == "Texture2D":
            try:
                textures.setdefault(obj.peek_name(), []).append(obj)
            except Exception:
                continue
        elif want_sprites and kind == "Sprite":
            try:
                sprites.setdefault(obj.peek_name(), []).append(obj)
            except Exception:
                continue
    return textures, sprites


def _pick(matches, name, path_id, kind):
    if path_id is not None:
        matches = [obj for obj in matches if obj.path_id == path_id]
    if len(matches) != 1:
        raise ValueError("bundle 内 %s %r 命中 %d 个（可用 path_id 消歧）" % (kind, name, len(matches)))
    return matches[0]


def _splice_block(touched, archive, begin, replacement):
    end = begin + len(replacement)
    consumed = 0
    for index, (logical, physical, raw, packed, kind) in enumerate(archive.blocks):
        if logical >= end:
            break
        if logical + raw <= begin:
            continue
        block = touched.get(index)
        if block is None:
            block = bytearray(archive.read(logical, logical + raw))
            touched[index] = block
        low = max(0, begin - logical)
        high = min(end - logical, raw)
        block[low:high] = replacement[consumed:consumed + high - low]
        consumed += high - low
    if consumed != len(replacement):
        raise IOError("未能把 %d 字节写入块表" % len(replacement))


def _publish_stage(input_bundle, archive, touched, patches_dir, prefix):
    records = []
    entries = []

    def record(pos, old, new):
        key = prefix + str(pos) + ".z"
        (Path(patches_dir) / key).write_bytes(zlib.compress(xor_bytes(old, new), 3))
        records.append([pos, len(old), len(new), sha(old), sha(new), key])

    shift = 0
    for index, (logical, physical, raw, packed, kind) in enumerate(archive.blocks):
        if index in touched:
            block = bytes(touched[index])
            compressed = compress_lz4(block)
            if len(compressed) < raw:
                new_bytes = compressed
                mode = 3
            else:
                new_bytes = block
                mode = 0
            with Path(input_bundle).open("rb") as stream:
                stream.seek(physical)
                old_bytes = stream.read(packed)
            if len(old_bytes) != packed:
                raise IOError("读取原始块失败: block %d" % index)
            record(physical, old_bytes, new_bytes)
            shift += len(new_bytes) - packed
            entries.append(struct.pack(">IIH", raw, len(new_bytes), (kind & ~63) | mode))
        else:
            entries.append(struct.pack(">IIH", raw, packed, kind))
    if not records:
        return [], shift
    with Path(input_bundle).open("rb") as stream:
        old_header = stream.read(archive.data_start)
    info = bytes(16) + struct.pack(">I", len(entries)) + b"".join(entries) + archive.tail
    packed_info = compress_lz4(info)
    new_start = (archive.table_start + len(packed_info) + 15) // 16 * 16
    new_size = archive.total + (new_start - archive.data_start) + shift
    header = bytearray(old_header[:archive.table_start])
    struct.pack_into(">QIII", header, archive.header_end,
                     new_size, len(packed_info), len(info), archive.flags)
    new_header = (bytes(header) + packed_info).ljust(new_start, b"\0")
    record(0, old_header, new_header)
    records.sort(key=lambda row: row[0])
    return records, shift


def build_bundle_stage(input_bundle, relative_file, textures, patches_dir,
                       prefix, sprites=(), resize=False):
    """Build one reversible UnityFS stage from the current bundle state.

    textures: [{"name": str, "image": path-or-PIL, "path_id": optional}]
    sprites:  [{"name": str, "path_id": optional}] rewrites a bone-free sprite
              mesh to its bounding quad (same pattern as the Alissa batch).

    Returns the stage dict; the caller writes it next to the delta files.
    The bundle is left untouched: the stage is verified on a temp rebuild.
    """
    input_bundle = Path(input_bundle)
    patches_dir = Path(patches_dir)
    patches_dir.mkdir(parents=True, exist_ok=True)
    old_hash = sha_file(input_bundle)
    archive = guild_assets.Archive(input_bundle)
    if archive.version < 7 or archive.flags != 579:
        raise ValueError("暂不支持该 UnityFS 布局: version=%d flags=%d" % (archive.version, archive.flags))
    env = archive.env()
    texture_index, sprite_index = _object_index(env, want_sprites=bool(sprites))
    touched = {}
    assets = []
    applied = []
    for item in textures:
        name = item["name"]
        obj = _pick(texture_index.get(name, []), name, item.get("path_id"), "Texture2D")
        record = guild_assets.texture_record(obj)
        node = record["node"]
        if node not in archive.nodes:
            raise ValueError("纹理 %r 的流节点不在包内: %s" % (name, node))
        node_offset, node_size = archive.nodes[node]
        begin = node_offset + record["offset"]
        size = record["size"]
        if begin + size > node_offset + node_size:
            raise ValueError("纹理 %r 超出流节点范围" % name)
        old_raw = archive.read(begin, begin + size)
        expected = (record["width"], record["height"])
        image = load_image(item["image"], None if resize else expected)
        if image.size != expected:
            if not resize:
                raise ValueError("图像尺寸 %s 与原纹理 %s 不同: %s" % (image.size, expected, name))
            image = image.resize(expected, Image.Resampling.LANCZOS)
        new_raw = guild_assets.encode_texture(image, record)
        if len(new_raw) != size:
            raise ValueError("编码长度 %d 与流长度 %d 不同: %s" % (len(new_raw), size, name))
        if new_raw == old_raw:
            applied.append({"kind": "texture", "name": name, "changed": False})
            continue
        _splice_block(touched, archive, begin, new_raw)
        assets.append([name, obj.path_id, sha(new_raw), begin, size])
        applied.append({"kind": "texture", "name": name, "changed": True,
                        "old": sha(old_raw), "new": sha(new_raw), "size": size})
    for item in sprites:
        name = item["name"]
        obj = _pick(sprite_index.get(name, []), name, item.get("path_id"), "Sprite")
        sprite = obj.read()
        if sprite.m_Bones:
            raise ValueError("骨骼精灵不支持自动 mesh 重写: %s" % name)
        raw = obj.get_raw_data()
        mesh = MeshHandler(sprite.m_RD, obj.version)
        mesh.process()
        verts = mesh.m_Vertices
        if not verts:
            raise ValueError("精灵没有顶点数据: %s" % name)
        xs = [p[0] for p in verts]
        ys = [p[1] for p in verts]
        corners = [(min(xs), min(ys)), (min(xs), max(ys)), (max(xs), max(ys)), (max(xs), min(ys))]
        quad = b"".join(struct.pack("<fff", x, y, 0) for x, y in corners)
        vertex_data = sprite.m_RD.m_VertexData.m_DataSize
        index_buffer = bytes(sprite.m_RD.m_IndexBuffer)
        if raw.count(vertex_data) != 1 or raw.count(index_buffer) != 1:
            raise ValueError("精灵原始数据不匹配，无法安全重写: %s" % name)
        replacement = raw.replace(vertex_data, quad + vertex_data[len(quad):])
        replacement = replacement.replace(index_buffer,
                                          struct.pack("<6H", 0, 1, 2, 0, 2, 3) + bytes(len(index_buffer) - 12))
        if replacement == raw:
            applied.append({"kind": "sprite", "name": name, "changed": False})
            continue
        cab = archive.cab_name()
        begin = archive.nodes[cab][0] + obj.byte_start
        _splice_block(touched, archive, begin, replacement)
        assets.append([name, obj.path_id, sha(replacement), begin, len(replacement)])
        applied.append({"kind": "sprite", "name": name, "changed": True,
                        "old": sha(raw), "new": sha(replacement), "size": len(replacement)})
    spec = {"file": relative_file, "old": old_hash, "regions": [], "assets": assets}
    if not touched:
        spec["new"] = old_hash
        spec["assets"] = []
        spec["applied"] = applied
        return spec
    records, _shift = _publish_stage(input_bundle, archive, touched, patches_dir, prefix)
    spec["regions"] = records
    with tempfile.TemporaryDirectory() as temp:
        built = Path(temp) / "built.bundle"
        rebuild_bundle(input_bundle, built, spec, patches_dir, False)
        spec["new"] = sha_file(built)
        verify_stage(spec, input_bundle, patches_dir)
    spec["applied"] = applied
    return spec


def verify_stage(spec, source_bundle, patches_dir):
    """Apply, hash, read back every asset and reverse the stage."""
    source = Path(source_bundle)
    if sha_file(source) != spec["old"]:
        raise ValueError("阶段输入哈希不符: %s" % source.name)
    if not spec["regions"]:
        if spec["new"] != spec["old"]:
            raise ValueError("空阶段 new 必须等于 old")
        return spec
    with tempfile.TemporaryDirectory() as temp:
        built = Path(temp) / "built.bundle"
        rebuild_bundle(source, built, spec, patches_dir, False)
        if sha_file(built) != spec["new"]:
            raise ValueError("阶段重建后的新哈希不符")
        archive = guild_assets.Archive(built)
        for name, identifier, expected, pos, size in spec["assets"]:
            blob = archive.read(pos, pos + size)
            if sha(blob) != expected:
                raise ValueError("阶段回读失败: %s" % name)
        back = Path(temp) / "back.bundle"
        rebuild_bundle(built, back, spec, patches_dir, True)
        if sha_file(back) != spec["old"]:
            raise ValueError("阶段反向还原哈希不符")
    return spec


def verify_stage_file(stage_path, patches_dir, source_bundle):
    spec = json.loads(Path(stage_path).read_text())
    return verify_stage(spec, source_bundle, patches_dir)


def readback_bundle(bundle_path, assets):
    """Re-read a list of [name, path_id, sha, pos, size] rows from a bundle."""
    archive = guild_assets.Archive(bundle_path)
    report = []
    for name, identifier, expected, pos, size in assets:
        actual = sha(archive.read(pos, pos + size))
        report.append({"name": name, "path_id": identifier, "expected": expected,
                       "actual": actual, "ok": actual == expected})
    return report


def load_stage_spec(path):
    return json.loads(Path(path).read_text())
