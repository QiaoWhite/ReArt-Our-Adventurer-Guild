"""Final offline menu renderer: 22 skinned layers + 7 grass tufts, camera-accurate."""
from __future__ import annotations

import argparse
import math
import struct
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
import UnityPy
from UnityPy.helpers.MeshHelper import MeshHandler

DATA = "Our Adventuring Guild_Data"
CHAR_ROOTS = ["MainMenuCharacter1V3", "MainMenuCharacter2V3", "MainMenuCharacter3V3", "MainMenuCharacter4V3"]
GRASS_ROOT = "MainMenuGrass"
ORTHO_SIZE = 5.0


# ---------- math ----------
def quat_to_matrix(q):
    x, y, z, w = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
        [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
        [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)],
    ], dtype=np.float64)


def euler_to_matrix(ex, ey, ez):
    hx, hy, hz = math.radians(ex) / 2, math.radians(ey) / 2, math.radians(ez) / 2
    qx = (math.sin(hx), 0.0, 0.0, math.cos(hx))
    qy = (0.0, math.sin(hy), 0.0, math.cos(hy))
    qz = (0.0, 0.0, math.sin(hz), math.cos(hz))

    def mul(a, b):
        ax, ay, az, aw = a
        bx, by, bz, bw = b
        return (aw * bx + ax * bw + ay * bz - az * by,
                aw * by - ax * bz + ay * bw + az * bx,
                aw * bz + ax * by - ay * bx + az * bw,
                aw * bw - ax * bx - ay * by - az * bz)

    q = mul(mul(qy, qx), qz)
    return quat_to_matrix(q)


def trs_matrix(pos, rot, scale=(1.0, 1.0, 1.0)):
    m = np.eye(4)
    m[:3, :3] = rot * np.asarray(scale, dtype=np.float64)[None, :]
    m[:3, 3] = pos
    return m


def local_matrix(t):
    q = t.m_LocalRotation
    return trs_matrix((t.m_LocalPosition.x, t.m_LocalPosition.y, t.m_LocalPosition.z),
                      quat_to_matrix((q.x, q.y, q.z, q.w)),
                      (t.m_LocalScale.x, t.m_LocalScale.y, t.m_LocalScale.z))


def comp_of(go, cls):
    for pair in go.m_Component:
        rd = pair.component.deref()
        if rd.type.name == cls:
            return rd, rd.read()
    return None, None


def descendants(t):
    yield t
    for ptr in t.m_Children:
        yield from descendants(ptr.deref_parse_as_object())


# ---------- clip decoding ----------
def parse_streamed_clip(clip_tree):
    data = clip_tree["m_MuscleClip"]["m_Clip"]["data"]["m_StreamedClip"]["data"]
    curves = {}
    i, n = 0, len(data)
    while i + 2 <= n:
        t_raw, count = data[i], data[i + 1]
        i += 2
        t = struct.unpack("<f", struct.pack("<I", t_raw & 0xFFFFFFFF))[0]
        if count == 0:
            break
        for _ in range(count):
            if i + 5 > n:
                break
            idx, in_s, out_s, _w, val = data[i:i + 5]
            i += 5
            curves.setdefault(idx, []).append((
                t,
                struct.unpack("<f", struct.pack("<I", in_s & 0xFFFFFFFF))[0],
                struct.unpack("<f", struct.pack("<I", out_s & 0xFFFFFFFF))[0],
                struct.unpack("<f", struct.pack("<I", val & 0xFFFFFFFF))[0],
            ))
    for idx in list(curves):
        curves[idx] = sorted((k for k in curves[idx] if math.isfinite(k[0])), key=lambda k: k[0])
    return curves


def sample_value(keys, t):
    if not keys:
        return 0.0
    if t <= keys[0][0]:
        return keys[0][3]
    if t >= keys[-1][0]:
        return keys[-1][3]
    lo = len(keys) - 2
    for i in range(len(keys) - 1):
        if keys[i][0] <= t <= keys[i + 1][0]:
            lo = i
            break
    t0, _i0, o0, v0 = keys[lo]
    t1, i1, _o1, v1 = keys[lo + 1]
    dt = t1 - t0
    if dt <= 1e-9:
        return v1
    u = (t - t0) / dt
    u2, u3 = u * u, u * u * u
    h00 = 2 * u3 - 3 * u2 + 1
    h10 = u3 - 2 * u2 + u
    h01 = -2 * u3 + 3 * u2
    h11 = u3 - u2
    return h00 * v0 + h10 * dt * o0 + h01 * v1 + h11 * dt * i1


# ---------- scene model ----------
class Layer:
    pass


class Unit:
    pass


def build_units(env, scene):
    units = []
    for name in CHAR_ROOTS + [GRASS_ROOT]:
        root_go = None
        for r in scene.objects.values():
            if r.type.name == "GameObject" and r.peek_name() == name:
                root_go = r.read()
                break
        _, root_t = comp_of(root_go, "Transform")
        _, animator = comp_of(root_go, "Animator")
        _, group = comp_of(root_go, "SortingGroup")
        ctrl = animator.m_Controller.deref_parse_as_object()
        clip = ctrl.m_AnimationClips[0].deref_parse_as_object()
        tree = clip.object_reader.read_typetree()
        curves = parse_streamed_clip(tree)
        by_path = {}

        def walk(t, path):
            by_path[zlib.crc32(path.encode())] = t
            node = t.m_GameObject.deref_parse_as_object()
            for ptr in t.m_Children:
                child = ptr.deref_parse_as_object()
                cname = child.m_GameObject.deref_parse_as_object().m_Name
                walk(child, path + "/" + cname if path else cname)

        walk(root_t, "")
        bindings = {}
        for bi, b in enumerate(tree["m_ClipBindingConstant"]["genericBindings"]):
            tr = by_path.get(b["path"])
            if tr is not None:
                bindings[bi] = tr.object_reader.path_id
        # root world
        chain = []
        node = root_t
        while node is not None:
            chain.append(node)
            node = node.m_Father.deref_parse_as_object() if node.m_Father else None
        root_world = np.eye(4)
        for n in reversed(chain):
            root_world = root_world @ local_matrix(n)
        unit = Unit()
        unit.name, unit.root_t, unit.root_world = name, root_t, root_world
        unit.group_order, unit.order = group.m_SortingOrder, None
        unit.curves, unit.bindings = curves, bindings
        unit.layers = []
        for t in descendants(root_t):
            go = t.m_GameObject.deref_parse_as_object()
            _, sr = comp_of(go, "SpriteRenderer")
            if sr is None:
                continue
            sp = sr.m_Sprite.deref_parse_as_object()
            rd = sp.m_RD
            tex = rd.texture.deref_parse_as_object()
            mesh = MeshHandler(rd, sp.object_reader.version)
            mesh.process()
            # renderer-local matrix (relative to unit root)
            rel = np.eye(4)
            c2 = []
            n2 = t
            root_pid = root_t.object_reader.path_id
            while n2 is not None and n2.object_reader.path_id != root_pid:
                c2.append(n2)
                n2 = n2.m_Father.deref_parse_as_object() if n2.m_Father else None
            for n in reversed(c2):
                rel = rel @ local_matrix(n)
            # rig scope path: tuft parent for grass, root otherwise
            scope = ""
            if name == GRASS_ROOT:
                parent = t.m_Father.deref_parse_as_object()
                scope = parent.m_GameObject.deref_parse_as_object().m_Name
            layer = Layer()
            layer.path = go.m_Name
            layer.renderer_path_id = sr.object_reader.path_id
            layer.sprite = sp
            layer.order = sr.m_SortingOrder
            layer.flip_x = bool(sr.m_FlipX)
            layer.flip_y = bool(sr.m_FlipY)
            layer.mesh = mesh
            layer.bones = list(sp.m_Bones)
            layer.rest = rest_matrices(list(sp.m_Bones))
            layer.renderer_local = rel
            layer.tex = tex
            layer.tex_rect = (rd.textureRect.x, rd.textureRect.y, rd.textureRect.width, rd.textureRect.height)
            layer.ppu = sp.m_PixelsToUnits
            layer.scope = scope
            layer.transform = t
            unit.layers.append(layer)
        units.append(unit)
    return units


def rest_matrices(sprite_bones):
    mats = [None] * len(sprite_bones)

    def build(i):
        if mats[i] is not None:
            return mats[i]
        sb = sprite_bones[i]
        m = trs_matrix((sb.position.x, sb.position.y, sb.position.z),
                       quat_to_matrix((sb.rotation.x, sb.rotation.y, sb.rotation.z, sb.rotation.w)))
        if sb.parentId >= 0:
            m = build(sb.parentId) @ m
        mats[i] = m
        return m

    for i in range(len(sprite_bones)):
        build(i)
    return mats


def pose_world(unit, t):
    """world matrices relative to unit root for every transform path, plus animated euler map."""
    animated = {}
    for bi, pid in unit.bindings.items():
        animated[pid] = (
            sample_value(unit.curves.get(bi * 3, []), t),
            sample_value(unit.curves.get(bi * 3 + 1, []), t),
            sample_value(unit.curves.get(bi * 3 + 2, []), t),
        )
    world = {}
    name_world = {}

    def walk(tf, parent_world, path, is_root=False):
        node = tf.m_GameObject.deref_parse_as_object()
        if tf.object_reader.path_id in animated and not is_root:
            ex, ey, ez = animated[tf.object_reader.path_id]
            local = trs_matrix((tf.m_LocalPosition.x, tf.m_LocalPosition.y, tf.m_LocalPosition.z),
                               euler_to_matrix(ex, ey, ez),
                               (tf.m_LocalScale.x, tf.m_LocalScale.y, tf.m_LocalScale.z))
        elif is_root:
            local = np.eye(4)
        else:
            local = local_matrix(tf)
        m = parent_world @ local
        world[path] = m
        name_world.setdefault(node.m_Name, []).append((path, m))
        for ptr in tf.m_Children:
            child = ptr.deref_parse_as_object()
            cname = child.m_GameObject.deref_parse_as_object().m_Name
            walk(child, m, path + "/" + cname if path else cname)

    walk(unit.root_t, np.eye(4), "", is_root=True)
    return world, name_world


def bone_matrix(layer, unit, world, name_world):
    """Animated bone matrix relative to the renderer."""
    inv_renderer = np.linalg.inv(layer.renderer_local)
    out = []
    for sb in layer.bones:
        cands = name_world.get(sb.name, [])
        chosen = None
        for path, m in cands:
            if layer.scope:
                if path == layer.scope + "/" + sb.name or path.startswith(layer.scope + "/") and path.split("/")[-1] == sb.name:
                    chosen = m
                    break
            else:
                if path.split("/")[-1] == sb.name:
                    chosen = m
                    break
        if chosen is None:
            out.append(None)
        else:
            out.append(inv_renderer @ chosen)
    return out


def deformed_vertices(layer, bone_mats):
    verts = np.asarray(layer.mesh.m_Vertices, dtype=np.float64)
    weights = np.asarray(layer.mesh.m_BoneWeights, dtype=np.float64)
    indices = np.asarray(layer.mesh.m_BoneIndices, dtype=np.int64)
    out = np.array(verts, copy=True)
    inv_rest = [np.linalg.inv(m) for m in layer.rest]
    for v in range(len(verts)):
        acc = np.zeros(3)
        total = 0.0
        for k in range(4):
            w = weights[v, k]
            if w <= 0:
                continue
            bi = indices[v, k]
            if bi >= len(layer.bones):
                continue
            M = bone_mats[bi]
            if M is None:
                M = layer.rest[bi]
            rel = M @ inv_rest[bi]
            acc += w * (rel @ np.array([verts[v, 0], verts[v, 1], verts[v, 2], 1.0]))[:3]
            total += w
        if total > 0:
            out[v] = acc / total
    return out


# ---------- raster ----------
def load_page(env, path_id):
    for r in env.objects:
        if r.type.name == "Texture2D" and r.path_id == path_id:
            img = r.read().image.convert("RGBA")
            return np.asarray(img, dtype=np.float64) / 255.0
    raise SystemExit("texture %s not found" % path_id)


def sample_bilinear(img, xs, ys):
    h, w = img.shape[:2]
    xs = np.clip(xs, 0, w - 1.0001)
    ys = np.clip(ys, 0, h - 1.0001)
    x0 = np.floor(xs).astype(np.int64)
    y0 = np.floor(ys).astype(np.int64)
    x1 = np.minimum(x0 + 1, w - 1)
    y1 = np.minimum(y0 + 1, h - 1)
    fx = xs - x0
    fy = ys - y0
    c00 = img[y0, x0]
    c10 = img[y0, x1]
    c01 = img[y1, x0]
    c11 = img[y1, x1]
    return ((c00 * (1 - fx)[:, None] + c10 * fx[:, None]) * (1 - fy)[:, None] +
            (c01 * (1 - fx)[:, None] + c11 * fx[:, None]) * fy[:, None])


def rasterize(canvas, layer, screen_xy, tex):
    """Alpha-blend one textured triangle mesh into canvas (H,W,4 float, y-down)."""
    uvs = np.asarray(layer.mesh.m_UV0, dtype=np.float64)
    tris = np.asarray(layer.mesh.m_IndexBuffer, dtype=np.int32).reshape(-1, 3)
    H, W = canvas.shape[:2]
    page_h, page_w = tex.shape[:2]
    rx, ry, rw, rh = layer.tex_rect
    any_px = False
    for tri in tris:
        p = screen_xy[tri]
        uv = uvs[tri]
        minx, miny = np.floor(p.min(axis=0)).astype(int)
        maxx, maxy = np.ceil(p.max(axis=0)).astype(int)
        minx = max(minx, 0); miny = max(miny, 0)
        maxx = min(maxx, W - 1); maxy = min(maxy, H - 1)
        if maxx <= minx or maxy <= miny:
            continue
        xs = np.arange(minx, maxx + 1) + 0.5
        ys = np.arange(miny, maxy + 1) + 0.5
        gx, gy = np.meshgrid(xs, ys)
        x0, y0 = p[0]; x1, y1 = p[1]; x2, y2 = p[2]
        den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(den) < 1e-12:
            continue
        b0 = ((y1 - y2) * (gx - x2) + (x2 - x1) * (gy - y2)) / den
        b1 = ((y2 - y0) * (gx - x2) + (x0 - x2) * (gy - y2)) / den
        b2 = 1.0 - b0 - b1
        inside = (b0 >= -1e-6) & (b1 >= -1e-6) & (b2 >= -1e-6)
        if not inside.any():
            continue
        any_px = True
        u = b0 * uv[0, 0] + b1 * uv[1, 0] + b2 * uv[2, 0]
        v = b0 * uv[0, 1] + b1 * uv[1, 1] + b2 * uv[2, 1]
        # UnityPy sprite mesh UVs are already in page space (0..1 over the whole page)
        px = u * (page_w - 1)
        py = (1.0 - v) * (page_h - 1)
        cols = sample_bilinear(tex, px[inside], py[inside])
        dst = canvas[miny:maxy + 1, minx:maxx + 1]
        sub = dst[inside]
        a = cols[:, 3:4]
        out_a = a + sub[:, 3:4] * (1 - a)
        rgb = (cols[:, :3] * a + sub[:, :3] * sub[:, 3:4] * (1 - a)) / np.maximum(out_a, 1e-8)
        blended = np.concatenate([rgb, out_a], axis=1)
        dst[inside] = blended
        canvas[miny:maxy + 1, minx:maxx + 1] = dst
    return any_px


def project(verts_world, unit, W, H):
    # world -> unit-root-relative is not needed; verts in root space -> root world -> world
    hom = np.concatenate([verts_world, np.ones((len(verts_world), 1))], axis=1)
    world = (unit.root_world @ hom.T).T
    aspect = W / H
    ndc_x = world[:, 0] / (ORTHO_SIZE * aspect)
    ndc_y = world[:, 1] / ORTHO_SIZE
    sx = (ndc_x + 1.0) * 0.5 * W
    sy = (1.0 - (ndc_y + 1.0) * 0.5) * H
    return np.stack([sx, sy], axis=1)


def render_units(units, env, W, H, t, supersample=2, include_chars=True, include_grass=True,
                 bg=None, page_cache=None):
    S = supersample
    canvas = np.zeros((H * S, W * S, 4), dtype=np.float64)
    if bg is not None:
        bg_img = Image.fromarray(np.clip(np.asarray(bg) * 255.0, 0, 255).astype(np.uint8)).convert("RGB")
        bg_img = bg_img.resize((W * S, H * S), Image.LANCZOS)
        canvas[:, :, :3] = np.asarray(bg_img, dtype=np.float64) / 255.0
        canvas[:, :, 3] = 1.0
    page_cache = page_cache if page_cache is not None else {}
    # draw order: group order (lower first), then layer order; grass last
    def key(unit):
        return (0 if unit.name != GRASS_ROOT else 1, unit.group_order)
    for unit in sorted(units, key=key):
        if unit.name != GRASS_ROOT and not include_chars:
            continue
        if unit.name == GRASS_ROOT and not include_grass:
            continue
        world, name_world = pose_world(unit, t)
        for layer in sorted(unit.layers, key=lambda l: l.order):
            pid = layer.tex.object_reader.path_id
            if pid not in page_cache:
                page_cache[pid] = load_page(env, pid)
            tex = page_cache[pid]
            bm = bone_matrix(layer, unit, world, name_world)
            verts = deformed_vertices(layer, bm)
            if layer.flip_x:
                verts[:, 0] = -verts[:, 0]
            if layer.flip_y:
                verts[:, 1] = -verts[:, 1]
            hom = np.concatenate([verts, np.ones((len(verts), 1))], axis=1)
            verts_root = (layer.renderer_local @ hom.T).T[:, :3]
            scr = project(verts_root, unit, W * S, H * S)
            rasterize(canvas, layer, scr, tex)
    img = Image.fromarray(np.clip(canvas * 255.0, 0, 255).astype(np.uint8), "RGBA")
    if S > 1:
        img = img.resize((W, H), Image.LANCZOS)
    return img


def load_scene(game_root):
    root = Path(game_root) / DATA
    env = UnityPy.load(str(root / "level1"), str(root / "sharedassets1.assets"))
    scene = next(c for c in env.files.values() if c.name == "level1")
    return env, scene


def background(game_root, env, W, H):
    page = load_page(env, 634)
    img = Image.fromarray(np.clip(page * 255.0, 0, 255).astype(np.uint8), "RGBA").convert("RGB")
    img = img.resize((W, H), Image.LANCZOS)
    return np.asarray(img, dtype=np.float64) / 255.0
