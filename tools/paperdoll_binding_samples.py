"""Read paper-doll bindings from the clean Unity data for Steam build 22403730."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
from uuid import UUID

import UnityPy


DLL_SHA256 = "1fd9327b3946ac6dd6fec37ee8573b82e505d13594902d8b226207d94f6aaae7"


class Reader:
    def __init__(self, raw, offset=0):
        self.raw = raw
        self.offset = offset

    def take(self, fmt):
        values = struct.unpack_from("<" + fmt, self.raw, self.offset)
        self.offset += struct.calcsize("<" + fmt)
        return values[0] if len(values) == 1 else values

    def string(self):
        length = self.take("I")
        end = self.offset + length
        if end > len(self.raw):
            raise ValueError("Truncated serialized string")
        value = self.raw[self.offset:end].decode("utf-8")
        self.offset = (end + 3) & ~3
        return value

    def done(self):
        if self.offset != len(self.raw):
            raise ValueError("Unexpected data after known serialized fields")


class GameData:
    def __init__(self, data):
        self.data = data
        self.files = {}

    def file(self, name):
        if name not in self.files:
            env = UnityPy.load(str(self.data / name))
            (asset,) = env.files.values()
            if asset.name != name:
                raise ValueError(f"Expected {name}, got {asset.name}")
            self.files[name] = asset
        return self.files[name]

    def pointer(self, owner, file_id, path_id, expected):
        if file_id == 0 and path_id == 0:
            return None
        if file_id < 0 or file_id > len(owner.externals) or path_id <= 0:
            raise ValueError(f"Invalid {expected} PPtr in {owner.name}: {file_id}, {path_id}")
        target = self.file(owner.externals[file_id - 1].path) if file_id else owner
        obj = target.objects[path_id]
        if obj.type.name != expected:
            raise ValueError(f"Expected {expected} in {target.name} #{path_id}, got {obj.type.name}")
        return obj

    def binding(self, container, path_id, name, script_name):
        owner = self.file(container)
        obj = self.pointer(owner, 0, path_id, "MonoBehaviour")
        reader = Reader(obj.get_raw_data(), 16)
        script = self.pointer(owner, *reader.take("iq"), "MonoScript")
        if script is None or script.read().m_ClassName != script_name or reader.string() != name:
            raise ValueError(f"Unexpected script or name for {container} #{path_id}")
        UUID(reader.string())  # BaseScriptableObject.ID, unneeded in the receipt.
        return owner, reader

    def ref(self, obj):
        if obj is None:
            return None
        result = {"container": obj.assets_file.name, "path_id": obj.path_id, "name": obj.peek_name()}
        if obj.type.name != "Sprite":
            return result
        sprite = obj.read()
        atlas_obj = self.pointer(obj.assets_file, sprite.m_SpriteAtlas.m_FileID,
                                 sprite.m_SpriteAtlas.m_PathID, "SpriteAtlas")
        key = sprite.m_RenderDataKey
        guid, local_id = key
        atlas = atlas_obj.read()
        (data,) = [item for candidate, item in atlas.m_RenderDataMap if candidate == key]
        page = self.pointer(atlas_obj.assets_file, data.texture.m_FileID,
                            data.texture.m_PathID, "Texture2D")
        result.update(
            atlas=self.ref(atlas_obj),
            render_key={"guid_words": [guid.data_0_, guid.data_1_, guid.data_2_, guid.data_3_],
                        "local_id": local_id},
            page=self.ref(page),
            rect_xywh=rect(sprite.m_Rect),
            atlas_rect_xywh=rect(data.textureRect),
            trim_offset_xy=[data.textureRectOffset.x, data.textureRectOffset.y],
            pivot_xy=[sprite.m_Pivot.x, sprite.m_Pivot.y],
            pixels_per_unit=sprite.m_PixelsToUnits,
            packing_settings_raw=data.settingsRaw,
        )
        return result

    def sprites(self, owner, reader):
        count = reader.take("I")
        if count > (len(reader.raw) - reader.offset) // 12:
            raise ValueError("Sprite list overruns serialized record")
        return [self.ref(self.pointer(owner, *reader.take("iq"), "Sprite")) for _ in range(count)]


def rect(value):
    return [value.x, value.y, value.width, value.height]


def hair(game, container, path_id, name):
    owner, reader = game.binding(container, path_id, name, "Hair")
    fields = {"HairPrefab": game.ref(game.pointer(owner, *reader.take("iq"), "GameObject"))}
    for field in ("FrontPortraitMale", "FrontPortraitFemale"):
        fields[field] = game.sprites(owner, reader)
    for field in ("MiddlePortraitMale", "MiddlePortraitFemale"):
        fields[field] = game.ref(game.pointer(owner, *reader.take("iq"), "Sprite"))
    for field in ("BackPortraitMale", "BackPortraitFemale"):
        fields[field] = game.sprites(owner, reader)
    alternate = reader.take("B3x")
    if alternate not in (0, 1):
        raise ValueError("Unexpected UseAlternateHead flag")
    fields["UseAlternateHead"] = bool(alternate)
    fields["HairGenderState"] = reader.take("i")
    fields["Name"] = reader.string()
    reader.done()
    return {"container": container, "path_id": path_id, "name": name, "fields": fields}


def face(game, container, path_id, name):
    owner, reader = game.binding(container, path_id, name, "Face")
    fields = {"Name": reader.string(),
              "BattlePrefab": game.ref(game.pointer(owner, *reader.take("iq"), "GameObject")),
              "GenderState": reader.take("i"),
              "MaleFaceImages": game.sprites(owner, reader),
              "FemaleFaceImage": game.sprites(owner, reader)}
    fields["BaseWeight"] = reader.take("f")
    reader.done()
    return {"container": container, "path_id": path_id, "name": name, "fields": fields}


def character_class(game, path_id, name, outfit_offset):
    container = "sharedassets1.assets"
    owner, reader = game.binding(container, path_id, name, "CharacterClass")
    # Exact record offsets for these two samples on the pinned build. The
    # preceding LocalizedString records have variable lengths.
    reader.offset = outfit_offset
    fields = {key: game.ref(game.pointer(owner, *reader.take("iq"), "GameObject"))
              for key in ("OutfitMale", "OutfitFemale")}
    fields["Helmet"] = game.ref(game.pointer(owner, *reader.take("iq"), "MonoBehaviour"))
    for gender in ("Male", "Female"):
        for suffix in ("", "Front", "SkinColorBase", "SkinColorShade"):
            fields[f"Portrait{gender}{suffix}"] = game.ref(game.pointer(owner, *reader.take("iq"), "Sprite"))
    return {"container": container, "path_id": path_id, "name": name, "fields": fields}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True, help="Clean game directory")
    args = parser.parse_args()
    data = args.game / "Our Adventuring Guild_Data"
    digest = hashlib.sha256((data / "Managed" / "Assembly-CSharp.dll").read_bytes()).hexdigest()
    if digest != DLL_SHA256:
        parser.error(f"Assembly-CSharp.dll SHA-256 {digest} does not match this build profile")
    game = GameData(data)
    shared = "sharedassets2.assets"
    samples = {
        "steam_build_id": 22403730,
        "assembly_csharp_sha256": digest,
        "hair": [hair(game, shared, 7493, "Hair_07"), hair(game, shared, 7502, "Hair16")],
        "face": [face(game, shared, 7476, "Face09"), face(game, shared, 7481, "Face14")],
        "character_class": [character_class(game, 44429, "Priest", 444),
                            character_class(game, 44431, "Rogue", 488)],
    }
    print(json.dumps(samples, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
