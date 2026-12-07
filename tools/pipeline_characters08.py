"""characters-08: upscale the anime batch, build frames, compile the stage."""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path("F:/Program Files/Steam/steamapps/common/Our Adventurer Guild")
TOOLS = ROOT / "GuildRepaint/tools"
CHARS = "Fiola,Selene,Shen,Yu,Witch,Misasa"


def run(cmd, timeout=None):
    started = time.time()
    print("+", " ".join(str(c) for c in cmd), flush=True)
    result = subprocess.run([str(c) for c in cmd], cwd=str(ROOT), capture_output=True, text=True,
                            timeout=timeout)
    tail = (result.stdout or "").strip().splitlines()[-6:]
    print("\n".join(tail), flush=True)
    if result.returncode != 0:
        print("STDERR:", (result.stderr or "")[-1200:], flush=True)
        raise SystemExit("command failed: %s" % cmd[1])
    print("  (%.1fs)" % (time.time() - started), flush=True)


if __name__ == "__main__":
    run([sys.executable, TOOLS / "upscale_comfy.py",
         "--input", "F:/dsh-tmp/npc-art/anime-matted",
         "--output", "F:/dsh-tmp/npc-art/anime-2k",
         "--target-height", "2030"])
    run([sys.executable, TOOLS / "anime_frames_keyed.py",
         "--art-dir", "F:/dsh-tmp/npc-art/anime-2k",
         "--atlas-exports", TOOLS.parent / "ArtSources/NPC-Groups",
         "--output", "F:/dsh-tmp/anime-frames-08",
         "--characters", CHARS])
    print("PIPELINE_DONE", flush=True)
