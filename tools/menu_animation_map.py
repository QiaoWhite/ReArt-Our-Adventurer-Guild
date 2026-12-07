"""Export the live main-menu sprite links from level1 without changing game files."""
from __future__ import annotations

import argparse
import csv
import hashlib
import zlib
from collections import Counter
from pathlib import Path

import UnityPy

PROJECT = Path(__file__).resolve().parents[1]
GAME_DATA = "Our Adventuring Guild_Data"
EXPECTED_LAYERS = {
    "MainMenuCharacter1V3": 5,
    "MainMenuCharacter2V3": 7,
    "MainMenuCharacter3V3": 4,
    "MainMenuCharacter4V3": 6,
    "MainMenuGrass": 7,
}
# Each description was checked against its actual cropped texture rectangle.
ART_REGIONS = {
    2615: "swordswoman front fringe",
    2552: "swordswoman face, greaves, armor and sword",
    2623: "swordswoman cape",
    2549: "swordswoman illuminated hair ribbon",
    2580: "swordswoman shaded rear hair",
    1519: "mage staff and gripping hand",
    2603: "mage orange focus in staff",
    2572: "mage upper cloak and pauldron",
    2547: "mage sleeve and lower cloak fold",
    2674: "mage narrow cloak edge",
    1502: "mage swept purple fringe",
    1390: "mage face and robe body",
    2693: "archer lighter forelock",
    1498: "archer green rear hair",
    2618: "archer face, armor and bow",
    2610: "archer ochre scarf",
    1496: "rogue scarf collar",
    1410: "rogue broad scarf tail",
    1478: "rogue narrow scarf tail",
    1374: "rogue silver hair front section",
    2560: "rogue body, face and lower coat",
    2675: "rogue silver hair rear section",
    2566: "grass tuft shared by seven skinned renderers",
}


def component(game_object, class_name):
    for pair in game_object.m_Component:
        reader = pair.component.deref()
        if reader.type.name == class_name:
            return reader.read()
    return None


def coordinate_tuple(value, attributes):
    return "|".join(format(getattr(value, name), ".9g") for name in attributes)


def node_name(transform):
    return transform.m_GameObject.deref().peek_name()


def ancestor_names(transform):
    ancestors = []
    while transform.m_Father:
        transform = transform.m_Father.deref_parse_as_object()
        ancestors.append(node_name(transform))
    return "/".join(reversed(ancestors))


def ancestor_pose(transform):
    chain = []
    while transform.m_Father:
        transform = transform.m_Father.deref_parse_as_object()
        position = coordinate_tuple(transform.m_LocalPosition, "xyz")
        rotation = coordinate_tuple(transform.m_LocalRotation, "xyzw")
        scale = coordinate_tuple(transform.m_LocalScale, "xyz")
        chain.append(f"{node_name(transform)}#{transform.object_reader.path_id} ({position};{rotation};{scale})")
    return "/".join(reversed(chain))


def descendants(transform, path=""):
    yield transform, path
    for ptr in transform.m_Children:
        node = ptr.deref_parse_as_object()
        child_path = f"{path}/{node_name(node)}" if path else node_name(node)
        yield from descendants(node, child_path)


def skin_component(game_object):
    for pair in game_object.m_Component:
        reader = pair.component.deref()
        if reader.type.name != "MonoBehaviour":
            continue
        behaviour = reader.read(check_read=False)
        if behaviour.m_Script.deref_parse_as_object().m_ClassName == "SpriteSkin":
            return reader
    raise ValueError(f"SpriteSkin missing on {game_object.m_Name}")


def object_hash(reader):
    return hashlib.sha256(reader.get_raw_data()).hexdigest()


def clip_information(controller):
    clips = [ptr.deref_parse_as_object() for ptr in controller.m_AnimationClips]
    counts = Counter((binding.typeID, binding.attribute)
                     for clip in clips for binding in clip.m_ClipBindingConstant.genericBindings)
    paths = {binding.path for clip in clips for binding in clip.m_ClipBindingConstant.genericBindings}
    return {
        "controller_path_id": controller.object_reader.path_id,
        "controller": controller.m_Name,
        "clip_path_ids": "|".join(str(clip.object_reader.path_id) for clip in clips),
        "clip_names": "|".join(clip.m_Name for clip in clips),
        "clip_sample_rates": "|".join(f"{clip.m_SampleRate:g}" for clip in clips),
        "clip_bindings_by_class_attribute": "|".join(f"{kind}/{attr}:{count}"
                                                    for (kind, attr), count in sorted(counts.items())),
        "clip_object_reference_slots": sum(len(clip.m_ClipBindingConstant.pptrCurveMapping) for clip in clips),
        "clip_object_sha256": "|".join(object_hash(clip.object_reader) for clip in clips),
        "controller_object_sha256": object_hash(controller.object_reader),
    }, paths


def renderer_row(root, transform, path, renderer, group, clip, animated_paths):
    sprite = renderer.m_Sprite.deref_parse_as_object()
    rd = sprite.m_RD
    texture = rd.texture.deref_parse_as_object()
    sx, sy, width, height = (getattr(rd.textureRect, k) for k in ("x", "y", "width", "height"))
    owner = root.m_GameObject.deref_parse_as_object()
    game_object = transform.m_GameObject.deref_parse_as_object()
    bones = [bone.name for bone in sprite.m_Bones]
    skin = skin_component(game_object)
    driven_bones = sorted(set(bones) & animated_paths)
    return {
        "scene": root.object_reader.assets_file.name,
        "parent_hierarchy": ancestor_names(root),
        "root": owner.m_Name,
        "root_path_id": owner.object_reader.path_id,
        "root_transform_path_id": root.object_reader.path_id,
        "root_local_position_xyz": coordinate_tuple(root.m_LocalPosition, "xyz"),
        "root_local_scale_xyz": coordinate_tuple(root.m_LocalScale, "xyz"),
        "renderer_path": path,
        "renderer_path_id": renderer.object_reader.path_id,
        "renderer_transform_path_id": transform.object_reader.path_id,
        "renderer_ancestors_local_trs": ancestor_pose(transform),
        "renderer_local_position_xyz": coordinate_tuple(transform.m_LocalPosition, "xyz"),
        "renderer_local_scale_xyz": coordinate_tuple(transform.m_LocalScale, "xyz"),
        "renderer_local_rotation_xyzw": coordinate_tuple(transform.m_LocalRotation, "xyzw"),
        "group_sorting_layer_id": group.m_SortingLayerID,
        "group_sorting_order": group.m_SortingOrder,
        "renderer_sorting_order": renderer.m_SortingOrder,
        "renderer_flip_x": int(renderer.m_FlipX),
        "renderer_flip_y": int(renderer.m_FlipY),
        "sprite_skin_path_id": skin.path_id,
        "sprite_skin_object_sha256": object_hash(skin),
        "sprite": sprite.m_Name,
        "sprite_path_id": sprite.object_reader.path_id,
        "sprite_object_sha256": object_hash(sprite.object_reader),
        "sprite_pivot_xy": coordinate_tuple(sprite.m_Pivot, "xy"),
        "sprite_pixels_to_unit": sprite.m_PixelsToUnits,
        "sprite_bone_count": len(bones),
        "sprite_mesh_vertex_count": rd.m_VertexData.m_VertexCount,
        "sprite_settings_raw": rd.settingsRaw,
        "texture_rect_offset_xy": coordinate_tuple(rd.textureRectOffset, "xy"),
        "sprite_bones": "|".join(bones),
        "directly_curved_bone_names": "|".join(driven_bones),
        "texture_file": texture.object_reader.assets_file.name,
        "texture": texture.m_Name,
        "texture_path_id": texture.object_reader.path_id,
        "texture_width": texture.m_Width,
        "texture_height": texture.m_Height,
        "texture_format": texture.m_TextureFormat,
        "texture_mip_count": texture.m_MipCount,
        "texture_stream_file": texture.m_StreamData.path,
        "texture_stream_offset": texture.m_StreamData.offset,
        "texture_stream_bytes": texture.m_StreamData.size,
        "texture_rect_x": sx,
        "texture_rect_y": sy,
        "texture_rect_width": width,
        "texture_rect_height": height,
        "art_region": ART_REGIONS[sprite.object_reader.path_id],
        **clip,
    }


def audit(game):
    data = game if game.name == GAME_DATA else game / GAME_DATA
    environment = UnityPy.load(str(data / "level1"), str(data / "sharedassets1.assets"))
    scene = next(container for container in environment.files.values() if container.name == "level1")
    roots = {}
    for reader in scene.objects.values():
        if reader.type.name == "GameObject" and reader.peek_name() in EXPECTED_LAYERS:
            root = reader.read()
            if root.m_Name in roots:
                raise ValueError(f"Ambiguous scene root: {root.m_Name}")
            roots[root.m_Name] = root
    rows = []
    for name, expected_layers in EXPECTED_LAYERS.items():
        game_object = roots[name]
        root_transform = component(game_object, "Transform")
        animator = component(game_object, "Animator")
        controller = animator.m_Controller.deref_parse_as_object()
        group = component(game_object, "SortingGroup")
        clip, paths = clip_information(controller)
        clip["animator_path_id"] = animator.object_reader.path_id
        nodes = list(descendants(root_transform))
        curved_paths = [node for _, node in nodes if zlib.crc32(node.encode()) in paths]
        layer_rows = []
        for transform, path in nodes:
            node = transform.m_GameObject.deref_parse_as_object()
            renderer = component(node, "SpriteRenderer")
            if renderer is None:
                continue
            # The seven grass instances have separate copies of the same named chain.
            scope = path.split("/")[0] if name == "MainMenuGrass" else ""
            bones = {
                nodepath.rsplit("/", 1)[-1]
                for nodepath in curved_paths
                if not scope or nodepath.startswith(scope + "/")
            }
            layer_rows.append(renderer_row(root_transform, transform, path, renderer, group, clip, bones))
        if len(layer_rows) != expected_layers:
            raise ValueError(f"Expected {expected_layers} renderers on {name}, found {len(layer_rows)}")
        rows.extend(sorted(layer_rows, key=lambda row: (-row["renderer_sorting_order"], row["renderer_path"])))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, default=PROJECT.parent)
    parser.add_argument("--output", type=Path, default=PROJECT / "Handoff" / "menu-animation-layers.csv")
    args = parser.parse_args()
    rows = audit(args.game)
    candidate = args.output.with_suffix(".tmp")
    with candidate.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    candidate.replace(args.output)
    print(f"Wrote {len(rows)} scene renderers to {args.output}")


if __name__ == "__main__":
    main()
