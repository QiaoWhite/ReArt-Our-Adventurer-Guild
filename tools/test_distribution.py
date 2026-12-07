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

from bundle_install import load_chain

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / "tools/payload"
DATA_NAME = "Our Adventuring Guild_Data"
EXE_NAME = "Our Adventuring Guild.exe"
PORTRAIT = "CustomPortraits/Female/GuildRepaint_Aster.png"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--installer", type=Path, default=ROOT / "Release/GuildRepaint-Setup.exe")
    parser.add_argument("--game", type=Path, default=ROOT.parent, help="当前已安装状态的游戏根目录")
    args = parser.parse_args()
    installer = args.installer
    if not installer.is_file():
        raise SystemExit("缺少安装器: %s" % installer)
    game = args.game
    if not (game / EXE_NAME).is_file() or not (game / DATA_NAME).is_dir():
        raise SystemExit("不是游戏根目录: %s" % game)
    rows = json.loads((PAYLOAD / "manifest.json").read_text(encoding="utf-8"))
    chain = [spec for _, spec in load_chain(PAYLOAD, ROOT / "tools/stages.json")]
    files = {row[1] for row in rows} | {chain[0]["file"]}
    portrait_bytes = (PAYLOAD / "portrait.png").read_bytes()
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
            source = game / DATA_NAME / name
            target = stage / DATA_NAME / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)

        def run(*flags):
            subprocess.run([str(installer), "--game", str(stage), *flags], check=True)

        def snapshot():
            return {name: digest(stage / DATA_NAME / name) for name in files}

        def check_ranges(hash_of):
            for name, file, offset, size, old, new, key in rows:
                with (stage / DATA_NAME / file).open("rb") as stream:
                    stream.seek(offset)
                    actual = hashlib.sha256(stream.read(size)).hexdigest()
                assert actual == (old if hash_of == "old" else new), name

        run("--restore")
        clean = snapshot()
        assert clean[chain[0]["file"]] == chain[0]["old"], "还原后 bundle 不是原版哈希"
        check_ranges("old")
        assert not (stage / DATA_NAME / PORTRAIT).exists(), "还原后仍存在自定义肖像"
        run("--restore")
        assert snapshot() == clean, "对已是原版的状态执行还原产生了副作用"

        run()
        installed = snapshot()
        assert installed[chain[0]["file"]] == chain[-1]["new"], "安装后 bundle 不是链尾哈希"
        check_ranges("new")
        assert digest(stage / DATA_NAME / PORTRAIT) == hashlib.sha256(portrait_bytes).hexdigest()

        run()
        assert snapshot() == installed, "重复安装改变了文件"

        run("--restore")
        assert snapshot() == clean, "还原没有回到原版状态"
        assert not (stage / DATA_NAME / PORTRAIT).exists()

        run()
        assert snapshot() == installed, "再次安装没有回到安装状态"
    print("PASS:", len(rows), "manifest ranges,", len(chain), "UnityFS stages,",
          sum(len(spec["assets"]) for spec in chain), "bundle objects,", len(files),
          "complete file hashes")


if __name__ == "__main__":
    main()
