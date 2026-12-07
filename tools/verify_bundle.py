"""Verify UnityFS byte ranges and the reverse transform before publishing.

Single stage (historical default, run it on a clean game tree):

    python tools/verify_bundle.py

Whole chain against a clean copy (used by the build pipeline):

    python tools/verify_bundle.py --chain --game F:/dsh-tmp/guild-clean

The chain mode rebuilds every stage forward from the original bundle, reads
every recorded object back from the rebuilt file, then reverses the whole
chain and checks the original whole-file hash.
"""
import argparse
import hashlib
import json
import tempfile
from pathlib import Path

import guild_assets
from bundle_art import DATA, PKG, ROOT, layout, slices, sha
from bundle_install import load_chains, rebuild_bundle


def sha_file(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(spec, original=None, patches=None):
    original = Path(original) if original else DATA / spec["file"]
    patches = Path(patches) if patches else PKG / "patches"
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "modified.bundle"
        recovered = Path(tmp) / "restored.bundle"
        rebuild_bundle(original, copy, spec, patches, False)
        with copy.open("rb") as fp:
            spec["new"] = hashlib.file_digest(fp, "sha256").hexdigest()
            fp.seek(0)
            blocks, *_ = layout(fp)
            for name, identifier, expected, pos, size in spec["assets"]:
                blob = b"".join(block[lo:hi] for _, block, lo, hi in slices(fp, blocks, pos, pos + size))
                assert sha(blob) == expected, name
        rebuild_bundle(copy, recovered, spec, patches, True)
        with recovered.open("rb") as fp:
            assert hashlib.file_digest(fp, "sha256").hexdigest() == spec["old"]
    return spec


def verify_chain(original_bundle, chain, patches, scratch=None):
    original = Path(original_bundle)
    patches = Path(patches)
    original_hash = sha_file(original)
    with tempfile.TemporaryDirectory(dir=scratch) as temp:
        temp = Path(temp)
        current = original
        for name, spec in chain:
            if sha_file(current) != spec["old"]:
                raise ValueError("阶段 %s 输入哈希不符" % name)
            if not spec["regions"]:
                if spec["new"] != spec["old"]:
                    raise ValueError("恒等阶段 %s 的 new 必须等于 old" % name)
                print("forward %-28s 恒等阶段 (%s)" % (name, spec["old"][:12]))
                continue
            built = temp / ("forward-" + name.replace(".", "_"))
            rebuild_bundle(current, built, spec, patches, False)
            if sha_file(built) != spec["new"]:
                raise ValueError("阶段 %s 新哈希不符" % name)
            archive = guild_assets.Archive(built)
            for asset_name, identifier, expected, pos, size in spec["assets"]:
                if sha(archive.read(pos, pos + size)) != expected:
                    raise ValueError("阶段 %s 回读失败: %s" % (name, asset_name))
            if current != original:
                current.unlink()
            current = built
            print("forward %-28s %s -> %s  (%d 个对象回读通过)" % (
                name, spec["old"][:12], spec["new"][:12], len(spec["assets"])))
        for name, spec in reversed(chain):
            if not spec["regions"]:
                continue
            back = temp / ("reverse-" + name.replace(".", "_"))
            rebuild_bundle(current, back, spec, patches, True)
            if sha_file(back) != spec["old"]:
                raise ValueError("阶段 %s 反向还原哈希不符" % name)
            current.unlink()
            current = back
            print("reverse %-28s -> %s" % (name, spec["old"][:12]))
        if sha_file(current) != original_hash:
            raise ValueError("整链反向没有回到原版整包哈希")
    print("PASS:", len(chain), "stages,", sum(len(spec["assets"]) for _, spec in chain),
          "objects read back, original whole-file hash restored")
    return chain


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--payload", type=Path, default=PKG)
    parser.add_argument("--stages", type=Path, default=ROOT / "tools/stages.json")
    parser.add_argument("--game", type=Path, default=ROOT.parent, help="干净游戏根目录（--chain 用）")
    parser.add_argument("--stage", default="bundle.json", help="单阶段校验的文件名")
    parser.add_argument("--chain", action="store_true", help="校验 tools/stages.json 整条链")
    parser.add_argument("--scratch", type=Path, default=None)
    args = parser.parse_args()
    if args.chain:
        chains = load_chains(args.payload, args.stages)
        game = args.game
        data = game / "Our Adventuring Guild_Data" if (game / "Our Adventuring Guild_Data").is_dir() else game
        for chain in chains:
            original = data / chain[0][1]["file"]
            if not original.is_file():
                raise SystemExit("找不到原版 bundle: %s" % original)
            print("Verify %s" % original.name, flush=True)
            verify_chain(original, chain, args.payload / "patches", args.scratch)
        return
    path = args.payload / args.stage
    spec = json.loads(path.read_text(encoding="utf-8"))
    spec = verify(spec, patches=args.payload / "patches")
    path.write_text(json.dumps(spec), encoding="utf-8")
    print("PASS", len(spec["assets"]), "UnityFS objects + full reversal", spec["new"])


if __name__ == "__main__":
    main()
