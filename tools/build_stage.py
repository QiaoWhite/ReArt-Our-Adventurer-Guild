"""Build one UnityFS stage or one top-level texture patch for Guild Repaint.

Bundle stage example:

    python tools/build_stage.py --input-game F:/dsh-tmp/guild-clean ^
        --stage-name bundle-v5 --spec batch.json --out F:/dsh-tmp/work/payload ^
        --register F:/dsh-tmp/work/stages.json

    batch.json:
    {"textures": [{"name": "Tree02", "image": "art/tree02.png"}],
     "sprites":  [{"name": "Alissa_Sad01"}]}

The stage JSON is written to <out>/<stage-name>.json and its block deltas to
<out>/patches/.  Before reporting success the command rebuilds the bundle in a
temporary directory, reads every patched object back and reverses the stage to
the input hash.

Top-level texture example (writes manifest.json / legacy.json rows instead):

    python tools/build_stage.py --top-level --clean-game F:/dsh-tmp/guild-clean ^
        --stage-name icons-v2 --spec icons.json --out F:/dsh-tmp/work/payload

Input always means the *current* install state (the bundle the stage will be
applied to); the original bytes are read from --clean-game / --input-game.
"""
import argparse
import json
import sys
from pathlib import Path

import build_lib
from bundle_install import load_chain


def read_spec(path):
    path = Path(path)
    return path, json.loads(path.read_text(encoding="utf-8"))


def resolve(base, name):
    path = Path(name)
    if path.is_absolute():
        return path
    candidate = Path(base) / path
    return candidate if candidate.exists() else path


def register(register_path, stage_file, stage, payload):
    register_path = Path(register_path)
    if register_path.is_file():
        data = json.loads(register_path.read_text(encoding="utf-8"))
        entries = data["stages"] if isinstance(data, dict) else data
    else:
        data = {"version": 1, "file": stage["file"], "stages": []}
        entries = data["stages"]
    names = [entry if isinstance(entry, str) else entry.get("file") or entry.get("name") for entry in entries]
    if stage_file in names:
        raise SystemExit("阶段 %s 已在 %s 中登记" % (stage_file, register_path))
    if names:
        chain = load_chain(payload, register_path)
        previous_name, previous = chain[-1]
        if stage["old"] != previous["new"]:
            raise SystemExit("新阶段 old=%s 与链尾 %s.new=%s 不连续" % (
                stage["old"][:12], previous_name, previous["new"][:12]))
        if stage["file"] != previous["file"]:
            raise SystemExit("新阶段目标 bundle 与链不一致")
    if isinstance(data, dict):
        data["stages"] = entries + [stage_file]
    else:
        data = entries + [stage_file]
    register_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("已登记阶段: %s" % register_path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--input-game", required=True, type=Path,
                        help="含当前已应用链状态的游戏根目录或 Data 目录")
    parser.add_argument("--stage-name", required=True, help="阶段名，例如 bundle-v5")
    parser.add_argument("--spec", required=True, type=Path, help="批次 JSON")
    parser.add_argument("--out", required=True, type=Path, help="输出 payload 目录（阶段 JSON + patches/）")
    parser.add_argument("--bundle", type=Path, default=None, help="显式指定输入 bundle")
    parser.add_argument("--prefix", default=None, help="块增量文件名前缀（默认 <stage-name>-block-）")
    parser.add_argument("--resize", action="store_true", help="允许把新图缩放到原纹理尺寸")
    parser.add_argument("--register", type=Path, default=None, help="把新阶段追加到该 stages JSON")
    parser.add_argument("--top-level", action="store_true", help="批次纹理是顶层 .assets 纹理，不是 bundle 阶段")
    parser.add_argument("--clean-game", type=Path, default=None, help="顶层模式的干净游戏副本")
    parser.add_argument("--bundle-relative", default=None, help="覆盖阶段 JSON 的 file 字段")
    args = parser.parse_args(argv)
    spec_path, spec = read_spec(args.spec)
    args.out.mkdir(parents=True, exist_ok=True)
    if args.top_level:
        if not args.clean_game:
            parser.error("--top-level 需要 --clean-game")
        results = []
        for item in spec.get("textures", []):
            image = resolve(spec_path.parent, item["image"])
            result = build_lib.update_texture(
                args.clean_game, item["name"], image, payload=args.out,
                path_id=item.get("path_id"), resize=args.resize,
                key_stem=item.get("key_stem"))
            results.append(result)
            print("顶层纹理 %s %s  %s -> %s" % (
                result["status"], item["name"], result["old"][:12], result["new"][:12]))
        print(json.dumps({"mode": "top-level", "textures": len(results), "payload": str(args.out)}))
        return 0
    bundle = build_lib.find_bundle(args.input_game, args.bundle)
    data = build_lib.data_dir(args.input_game)
    relative = args.bundle_relative or bundle.relative_to(data).as_posix()
    textures = []
    for item in spec.get("textures", []):
        textures.append({"name": item["name"],
                         "image": resolve(spec_path.parent, item["image"]),
                         "path_id": item.get("path_id")})
    sprites = [{"name": item["name"], "path_id": item.get("path_id")}
               for item in spec.get("sprites", [])]
    prefix = args.prefix or (args.stage_name + "-block-")
    stage = build_lib.build_bundle_stage(bundle, relative, textures, args.out / "patches",
                                         prefix, sprites=sprites, resize=args.resize)
    stage["stage"] = args.stage_name
    stage_path = args.out / (args.stage_name + ".json")
    stage_path.write_text(json.dumps(stage, ensure_ascii=False), encoding="utf-8")
    changed = [row for row in stage.get("applied", []) if row.get("changed")]
    summary = {
        "mode": "bundle-stage",
        "stage": args.stage_name,
        "path": str(stage_path),
        "old": stage["old"],
        "new": stage["new"],
        "regions": len(stage["regions"]),
        "assets": len(stage["assets"]),
        "changed": len(changed),
        "identity": not stage["regions"],
    }
    print(json.dumps(summary, ensure_ascii=False))
    if args.register:
        register(args.register, args.stage_name + ".json", stage, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
