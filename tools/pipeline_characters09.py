"""characters-09 pipeline: narrow-pose anime batch -> upscale -> frames -> build.

Steps:
  1. Lanczos upscale matted art to content height 2030
  2. anime_mouth_frames -> per-sprite frames + frame-plan
  3. char_build on the disposable workspace/build copy
"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path("F:/Program Files/Steam/steamapps/common/Our Adventurer Guild")
TOOLS = ROOT / "GuildRepaint/tools"
CHARS = "Fiola,Selene,Shen,Yu,Witch,Misasa"
MATTED = "F:/dsh-tmp/npc-art/anime-matted-v2"
UPSCALED = "F:/dsh-tmp/npc-art/anime-2k-v2"
FRAMES = "F:/dsh-tmp/anime-frames-09"
WORKSPACE = "F:/dsh-tmp/char-work-09"
GAME = "F:/dsh-tmp/build-game"
BATCH = "characters-09"


def run(cmd, timeout=None):
    started = time.time()
    print("+", " ".join(str(c) for c in cmd), flush=True)
    result = subprocess.run([str(c) for c in cmd], cwd=str(ROOT), capture_output=True, text=True,
                            timeout=timeout)
    print("\n".join((result.stdout or "").strip().splitlines()[-6:]), flush=True)
    if result.returncode != 0:
        print("STDERR:", (result.stderr or "")[-1500:], flush=True)
        raise SystemExit("command failed: %s" % cmd[1])
    print("  (%.1fs)" % (time.time() - started), flush=True)


if __name__ == "__main__":
    run([sys.executable, TOOLS / "upscale_lanczos.py", "--input", MATTED,
         "--output", UPSCALED, "--target-height", "2030"])
    run([sys.executable, TOOLS / "anime_mouth_frames.py", "--art-dir", UPSCALED,
         "--atlas-exports", TOOLS.parent / "ArtSources/NPC-Groups",
         "--output", FRAMES, "--characters", CHARS])
    run([sys.executable, TOOLS / "char_build.py", "--workspace", WORKSPACE,
         "--game", GAME, "--frame-plan", FRAMES + "/frame-plan.json",
         "--batch", BATCH, "--characters", CHARS])
    print("PIPELINE09_DONE", flush=True)
