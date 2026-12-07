"""Exercise the shipped EXE on a private copy of the installed build.

The stage chain comes from tools/stages.json (no hard-coded file names).
Coverage: restore -> clean original -> install whole chain -> install again
(idempotent) -> restore -> install again.  Every manifest byte range and every
affected file is hashed, and the portrait file creation/removal is checked.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from bundle_install import load_chains, load_legacy_versions

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / "tools/payload"
DATA_NAME = "Our Adventuring Guild_Data"
EXE_NAME = "Our Adventuring Guild.exe"
PORTRAIT = "CustomPortraits/Female/GuildRepaint_Aster.png"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_frozen_payload(installer, payload, stage_file, chain, rows):
    from PyInstaller.archive.readers import CArchiveReader

    archive = CArchiveReader(str(installer))
    members = {name.replace("\\", "/"): name for name in archive.toc}
    files = {"stages.json": stage_file}
    specification_files = ["manifest.json", "legacy.json", "legacy_versions.json", "portrait.png"]
    specification_files += [name for name, _ in chain]
    for name in specification_files:
        path = payload / name
        if path.is_file():
            files["payload/" + name] = path
    patches = {row[6] for row in rows}
    patches.update(key for _, spec in chain for *_, key in spec["regions"])
    patches.update(key for versions in load_legacy_versions(payload).values() for key in versions.values())
    for key in patches:
        files["payload/patches/" + key] = payload / "patches" / key
    for name, path in files.items():
        if name not in members or hashlib.sha256(archive.extract(members[name])).hexdigest() != digest(path):
            raise ValueError("安装器内嵌文件与当前发行载荷不符: " + name)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--installer", type=Path, default=ROOT / "Release/GuildRepaint-Setup.exe")
    parser.add_argument("--game", type=Path, default=ROOT.parent, help="当前已安装状态的游戏根目录")
    parser.add_argument("--payload", type=Path, default=PAYLOAD, help="候选安装器内嵌 payload 对应的源目录")
    parser.add_argument("--stages", type=Path, default=ROOT / "tools/stages.json", help="候选安装器的阶段链文件")
    parser.add_argument("--clean-game", type=Path, help="提供已验证的干净原版，用于比较还原后的全部文件哈希")
    parser.add_argument("--previous-installer", type=Path, help="先安装此历史发行版，再原地升级")
    args = parser.parse_args()
    installer = args.installer
    if not installer.is_file():
        raise SystemExit("缺少安装器: %s" % installer)
    game = args.game
    if not (game / EXE_NAME).is_file() or not (game / DATA_NAME).is_dir():
        raise SystemExit("不是游戏根目录: %s" % game)
    rows = json.loads((args.payload / "manifest.json").read_text(encoding="utf-8"))
    named_chains = load_chains(args.payload, args.stages)
    all_named_stages = [stage for chain in named_chains for stage in chain]
    check_frozen_payload(installer, args.payload, args.stages, all_named_stages, rows)
    chains = [[spec for _, spec in chain] for chain in named_chains]
    main_chain = chains[0]
    old_bundles = {chain[0]["file"]: chain[0]["old"] for chain in chains}
    new_bundles = {chain[0]["file"]: chain[-1]["new"] for chain in chains}
    files = {row[1] for row in rows} | set(old_bundles)
    portrait_bytes = (args.payload / "portrait.png").read_bytes()
    if args.previous_installer and not args.clean_game:
        parser.error("--previous-installer requires --clean-game")
    if args.clean_game:
        clean_data = args.clean_game / DATA_NAME
        clean_hashes = {name: digest(clean_data / name) for name in files}
        assert all(clean_hashes[name] == sha for name, sha in old_bundles.items()), "指定基线不是原版"
    else:
        clean_hashes = None
    with tempfile.TemporaryDirectory() as temp:
        stage = Path(temp)
        shutil.copy2(game / EXE_NAME, stage / EXE_NAME)
        # Some file-system sandboxes refuse PyInstaller onefile extraction when
        # the EXE is launched from inside the sandboxed workspace, so execute a
        # byte-identical copy from the system temp directory.
        installer_copy = stage / installer.name
        shutil.copy2(installer, installer_copy)
        installer = installer_copy
        for name in files:
            source = (args.clean_game or game) / DATA_NAME / name
            target = stage / DATA_NAME / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)

        def run(*flags):
            subprocess.run([str(installer), "--game", str(stage), *flags], check=True)

        def snapshot():
            return {name: digest(stage / DATA_NAME / name) for name in files}

        def check_bundle_hashes(snap, expected):
            for name, sha in expected.items():
                assert snap[name] == sha, "bundle 哈希不符: " + name

        def check_ranges(hash_of):
            for name, file, offset, size, old, new, key in rows:
                with (stage / DATA_NAME / file).open("rb") as stream:
                    stream.seek(offset)
                    actual = hashlib.sha256(stream.read(size)).hexdigest()
                assert actual == (old if hash_of == "old" else new), name

        if args.previous_installer:
            previous = stage / "previous-installer.exe"
            shutil.copy2(args.previous_installer, previous)
            subprocess.run([str(previous), "--game", str(stage)], check=True)
            previous_snapshot = snapshot()
            assert previous_snapshot[main_chain[0]["file"]] in {spec["new"] for spec in main_chain[:-1]}, (
                "历史安装器未到达可识别的旧阶段"
            )
            run()
            check_bundle_hashes(snapshot(), new_bundles)
            check_ranges("new")
            assert digest(stage / DATA_NAME / PORTRAIT) == hashlib.sha256(portrait_bytes).hexdigest()
            print("PASS: previous installer upgrade", flush=True)

        run("--restore")
        clean = snapshot()
        check_bundle_hashes(clean, old_bundles)
        if clean_hashes is not None:
            assert clean == clean_hashes, "还原文件与独立原版基线不符"
        check_ranges("old")
        assert not (stage / DATA_NAME / PORTRAIT).exists(), "还原后仍存在自定义肖像"
        run("--restore")
        assert snapshot() == clean, "对已是原版的状态执行还原产生了副作用"

        run()
        installed = snapshot()
        check_bundle_hashes(installed, new_bundles)
        check_ranges("new")
        assert digest(stage / DATA_NAME / PORTRAIT) == hashlib.sha256(portrait_bytes).hexdigest()

        run()
        assert snapshot() == installed, "重复安装改变了文件"

        run("--restore")
        assert snapshot() == clean, "还原没有回到原版状态"
        assert not (stage / DATA_NAME / PORTRAIT).exists()

        run()
        assert snapshot() == installed, "再次安装没有回到安装状态"
    print("PASS:", len(rows), "manifest ranges,", len(all_named_stages), "UnityFS stages,",
          sum(len(spec["assets"]) for _, spec in all_named_stages), "bundle objects,", len(files),
          "complete file hashes")


if __name__ == "__main__":
    main()
