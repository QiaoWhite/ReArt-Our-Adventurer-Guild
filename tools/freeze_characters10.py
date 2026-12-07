"""Freeze pipeline for the NPC batch (characters-10).

Assumes the NPC batch produced:
  F:/dsh-tmp/npc-art/anime-new/<char>/<group>.png            (raw, chroma bg)
  F:/dsh-tmp/npc-art/anime-new-matted/<char>/<group>-00-doubao.png
and that ArtSources/NPC-Groups/<char>/character.json exists.
"""
import argparse
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path("F:/Program Files/Steam/steamapps/common/Our Adventurer Guild")
TOOLS = ROOT / "GuildRepaint/tools"
GAME = "F:/dsh-tmp/game09"


def run(cmd, timeout=None):
    started = time.time()
    print("+", " ".join(str(c) for c in cmd), flush=True)
    result = subprocess.run([str(c) for c in cmd], cwd=str(ROOT), capture_output=True, text=True,
                            timeout=timeout)
    print("\n".join((result.stdout or "").strip().splitlines()[-8:]), flush=True)
    if result.returncode != 0:
        print("STDERR:", (result.stderr or "")[-2500:], flush=True)
        raise SystemExit("command failed: %s" % cmd[1])
    print("  (%.1fs)" % (time.time() - started), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--characters", required=True)
    parser.add_argument("--batch", default="characters-10")
    parser.add_argument("--workspace", default="F:/dsh-tmp/char-work-10")
    parser.add_argument("--game", default=GAME)
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    tag = args.batch.replace("characters-", "")
    workspace = Path(args.workspace)
    if not workspace.exists():
        source = Path("F:/dsh-tmp/char-work-dlc")  # already carries the DLC chain
        print("preparing workspace from", source, flush=True)
        workspace.mkdir(parents=True)
        shutil.copytree(source / "payload", workspace / "payload")
        shutil.copy2(source / "stages.json", workspace / "stages.json")
    upscaled = "F:/dsh-tmp/npc-art/anime-new-2k"
    frames = "F:/dsh-tmp/anime-frames-%s" % tag
    run([sys.executable, TOOLS / "upscale_lanczos.py", "--input",
         "F:/dsh-tmp/npc-art/anime-new-matted", "--output", upscaled,
         "--target-height", "2030"])
    run([sys.executable, TOOLS / "anime_mouth_frames.py", "--art-dir", upscaled,
         "--atlas-exports", TOOLS.parent / "ArtSources/NPC-Groups", "--output", frames,
         "--characters", args.characters])
    if args.prepare_only:
        print("PREPARE_ONLY_DONE", flush=True)
        return
    run([sys.executable, TOOLS / "char_build.py", "--workspace", str(workspace),
         "--game", args.game, "--frame-plan", frames + "/frame-plan.json",
         "--batch", args.batch, "--characters", args.characters])
    print("FREEZE_BUILD_DONE", flush=True)


if __name__ == "__main__":
    main()
