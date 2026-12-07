"""characters-10 pipeline: new anime NPC batch -> upscale -> frames -> build.

Usage: python pipeline_characters10.py --characters Barret,Merchant,Emily --batch characters-11
"""
import argparse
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
        print("STDERR:", (result.stderr or "")[-2000:], flush=True)
        raise SystemExit("command failed: %s" % cmd[1])
    print("  (%.1fs)" % (time.time() - started), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--characters", required=True)
    parser.add_argument("--batch", required=True)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--game", default=GAME)
    args = parser.parse_args()
    tag = args.batch.replace("characters-", "")
    upscaled = "F:/dsh-tmp/npc-art/anime-new-2k-%s" % tag
    frames = "F:/dsh-tmp/anime-frames-%s" % tag
    run([sys.executable, TOOLS / "upscale_lanczos.py", "--input",
         "F:/dsh-tmp/npc-art/anime-new-matted", "--output", upscaled,
         "--target-height", "2030"])
    run([sys.executable, TOOLS / "anime_mouth_frames.py", "--art-dir", upscaled,
         "--atlas-exports", TOOLS.parent / "ArtSources/NPC-Groups", "--output", frames,
         "--characters", args.characters])
    run([sys.executable, TOOLS / "char_build.py", "--workspace", args.workspace,
         "--game", args.game, "--frame-plan", frames + "/frame-plan.json",
         "--batch", args.batch, "--characters", args.characters])
    print("PIPELINE_DONE", flush=True)


if __name__ == "__main__":
    main()
