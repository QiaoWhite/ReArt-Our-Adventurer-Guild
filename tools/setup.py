"""Offline installer for the Windows edition of Guild Repaint."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import zlib
import msvcrt
from bundle_install import load_chains, load_legacy_versions, rebuild_bundle

BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
PAYLOAD = BASE / "payload"
DATA = "Our Adventuring Guild_Data"
PORTRAIT = Path("CustomPortraits/Female/GuildRepaint_Aster.png")


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def find_stages_file():
    for candidate in (BASE / "stages.json", PAYLOAD / "stages.json"):
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("安装包缺少 stages.json，无法验证 UnityFS 阶段链。")


def xor(source, delta):
    if len(source) != len(delta):
        raise ValueError("补丁长度错误")
    return (int.from_bytes(source, "little") ^ int.from_bytes(delta, "little")).to_bytes(len(source), "little")


def update(root, restore, log):
    data = root / DATA
    if not (root / "Our Adventuring Guild.exe").is_file() or not data.is_dir():
        raise ValueError("请选择含有游戏 EXE 的根目录。")
    state = root / ".guild-repaint"
    state.mkdir(exist_ok=True)
    with (state / "lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        journal = state / "transaction.json"
        entries = json.loads((PAYLOAD / "manifest.json").read_text(encoding="utf-8"))
        legacy_versions = load_legacy_versions(PAYLOAD)
        groups = {}
        for name, file, offset, size, old, new, key in entries:
            groups.setdefault(file, []).append((name, offset, size, old, new, key))
        chains = [[spec for _, spec in chain] for chain in load_chains(PAYLOAD, find_stages_file())]
        allowed = set(groups) | {str(PORTRAIT)} | {chain[0]["file"] for chain in chains}
        if journal.exists():
            recover(data, state, journal, allowed)
        for backup in state.glob("old-*"):
            if backup.name[4:].isdigit() and backup.is_file():
                backup.unlink()
        portrait = data / PORTRAIT
        portrait_bytes = (PAYLOAD / "portrait.png").read_bytes()
        if portrait.exists() and portrait.read_bytes() != portrait_bytes:
            raise ValueError("同名肖像已被修改，已停止安装。")
        with tempfile.TemporaryDirectory(dir=state) as staging:
            stage = Path(staging)
            changes = []
            stage_count = 0
            for file, rows in groups.items():
                target = data / file
                output = stage / file
                with target.open("rb") as source:
                    for name, offset, size, old, new, key in rows:
                        source.seek(offset)
                        raw = source.read(size)
                        before, after = (new, old) if restore else (old, new)
                        current = digest(raw)
                        if current == after:
                            continue
                        legacy_delta = legacy_versions.get(key, {}).get(current)
                        if legacy_delta:
                            raw = xor(raw, zlib.decompress((PAYLOAD / "patches" / legacy_delta).read_bytes()))
                            if digest(raw) != old:
                                raise ValueError("旧版补丁损坏：" + name)
                            if restore:
                                if not output.exists():
                                    shutil.copy2(target, output)
                                    changes.append((file, str(output)))
                                with output.open("r+b") as dest:
                                    dest.seek(offset)
                                    dest.write(raw)
                                continue
                            current = old
                        if current != before:
                            raise ValueError("游戏版本或其他模组发生冲突：" + name)
                        patch = zlib.decompress((PAYLOAD / "patches" / key).read_bytes())
                        result = xor(raw, patch)
                        if digest(result) != after:
                            raise ValueError("补丁校验失败：" + name)
                        if not output.exists():
                            shutil.copy2(target, output)
                            changes.append((file, str(output)))
                        with output.open("r+b") as dest:
                            dest.seek(offset)
                            dest.write(result)
            for bundle_index, chain in enumerate(chains):
                bundle = chain[0]
                filename = bundle["file"]
                target = data / filename
                if bundle_index and not target.exists():
                    continue
                stage_count += len(chain)
                with target.open("rb") as stream:
                    current = hashlib.file_digest(stream, "sha256").hexdigest()
                states = [bundle["old"]] + [spec["new"] for spec in chain]
                if current not in states:
                    raise ValueError("UnityFS version conflict: " + target.name)
                index = states.index(current)
                steps = reversed(chain[:index]) if restore else chain[index:]
                source = target
                for i, patch in enumerate(steps):
                    output = stage / ("rebuilt-%d-%d.bundle" % (bundle_index, i))
                    rebuild_bundle(source, output, patch, PAYLOAD / "patches", restore)
                    expected = patch["old"] if restore else patch["new"]
                    with output.open("rb") as stream:
                        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                            raise ValueError("UnityFS file verification failed.")
                    if source != target:
                        source.unlink()
                    source = output
                if source != target:
                    changes.append((filename, str(source)))
            if portrait.exists() == restore:
                new_portrait = stage / "portrait.png"
                if not restore:
                    new_portrait.write_bytes(portrait_bytes)
                changes.append((str(PORTRAIT), None if restore else str(new_portrait)))
            records = [[file, (data / file).exists()] for file, _ in changes]
            tmp = state / "pending.tmp"
            tmp.write_text(json.dumps(records), encoding="utf-8")
            os.replace(tmp, journal)
            try:
                for i, (file, new_path) in enumerate(changes):
                    target = data / file
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if target.exists():
                        os.replace(target, state / ("old-" + str(i)))
                    if new_path:
                        os.replace(new_path, target)
                journal.unlink()
            except BaseException:
                recover(data, state, journal, allowed)
                raise
            for i in range(len(changes)):
                (state / ("old-" + str(i))).unlink(missing_ok=True)
        log(("还原完成" if restore else "安装完成") + "，已核对 %d 项顶层资源、%d 段 UnityFS 增量。" % (len(entries), stage_count))


def recover(data, state, journal, allowed):
    records = json.loads(journal.read_text(encoding="utf-8"))
    for file, existed in records:
        if file not in allowed or type(existed) is not bool:
            raise ValueError("Invalid recovery journal.")
    for i, (file, existed) in enumerate(records):
        backup = state / ("old-" + str(i))
        if backup.exists():
            os.replace(backup, data / file)
        elif not existed:
            (data / file).unlink(missing_ok=True)
    journal.unlink()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--game", type=Path)
    parser.add_argument("--restore", action="store_true")
    args = parser.parse_args()
    if args.game:
        update(args.game, args.restore, print)
        return
    import tkinter as tk
    from tkinter import filedialog, messagebox
    ui = tk.Tk()
    ui.withdraw()
    game = filedialog.askdirectory(title="选择 Our Adventurer Guild 安装目录")
    if not game:
        return
    mode = messagebox.askyesnocancel("公会美术模组", "请先退出游戏。\n\n是：安装模组\n否：还原原版\n取消：退出")
    if mode is None:
        return
    try:
        update(Path(game), not mode, lambda s: messagebox.showinfo("公会美术模组", s))
    except Exception as err:
        messagebox.showerror("操作未完成", str(err))
if __name__ == "__main__":
    main()
