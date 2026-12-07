"""Apply or reverse the ordered UnityFS stage chain on a game copy.

Examples:

    python tools/stage_apply.py --game F:/dsh-tmp/buildtest --check
    python tools/stage_apply.py --game F:/dsh-tmp/buildtest
    python tools/stage_apply.py --game F:/dsh-tmp/buildtest --restore

Every step checks the recorded source hash, rebuilds the bundle in a temporary
directory, checks the result hash and only then replaces the file atomically.
The chain comes from --stages (default tools/stages.json), the deltas from
--payload (default tools/payload).  Always point --game at a copy: the target
bundle is replaced in place.
"""
import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

from bundle_install import load_chain, rebuild_bundle

DATA_NAME = "Our Adventuring Guild_Data"


def sha_file(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--game", required=True, type=Path, help="游戏根目录或 Data 目录（建议先复制副本）")
    parser.add_argument("--restore", action="store_true", help="反向还原到原版")
    parser.add_argument("--check", action="store_true", help="只报告当前状态，不写文件")
    parser.add_argument("--payload", type=Path, default=Path(__file__).resolve().parent / "payload")
    parser.add_argument("--stages", type=Path, default=Path(__file__).resolve().parent / "stages.json")
    parser.add_argument("--bundle", type=Path, default=None)
    args = parser.parse_args(argv)
    game = Path(args.game)
    data = game / DATA_NAME if (game / DATA_NAME).is_dir() else game
    if not data.is_dir():
        raise SystemExit("找不到游戏 Data 目录: %s" % data)
    try:
        chain = load_chain(args.payload, args.stages)
    except (FileNotFoundError, ValueError) as err:
        raise SystemExit("阶段链无效: %s" % err)
    target = Path(args.bundle) if args.bundle else data / chain[0][1]["file"]
    if not target.is_file():
        raise SystemExit("找不到目标 bundle: %s" % target)
    states = [chain[0][1]["old"]] + [spec["new"] for _, spec in chain]
    names = ["original"] + [name for name, _ in chain]
    current = sha_file(target)
    if current not in states:
        raise SystemExit("bundle 哈希 %s... 不在已记录链中（安装状态冲突）" % current[:16])
    index = states.index(current)
    if args.check:
        print(json.dumps({"target": str(target), "hash": current, "state": names[index],
                          "index": index, "stages": len(chain), "chain": names},
                         ensure_ascii=False))
        return 0
    steps = list(reversed(chain[:index])) if args.restore else chain[index:]
    patches = args.payload / "patches"
    for name, spec in steps:
        expected = spec["old"] if args.restore else spec["new"]
        if not spec["regions"]:
            if current != expected:
                raise SystemExit("恒等阶段 %s 状态不符: %s" % (name, current[:16]))
            print("跳过恒等阶段 %s (%s)" % (name, current[:12]))
            continue
        with tempfile.TemporaryDirectory(dir=target.parent) as temp:
            built = Path(temp) / "rebuilt.bundle"
            try:
                rebuild_bundle(target, built, spec, patches, args.restore)
            except ValueError as err:
                raise SystemExit("阶段 %s 失败: %s" % (name, err))
            if sha_file(built) != expected:
                raise SystemExit("阶段 %s 重建哈希不符" % name)
            os.replace(built, target)
        current = expected
        print("%s %s -> %s" % ("还原" if args.restore else "应用", name, current[:12]))
    final = sha_file(target)
    print(json.dumps({"target": str(target), "hash": final,
                      "state_index": 0 if args.restore else len(chain),
                      "state": names[0] if args.restore else names[-1]},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
