#!/usr/bin/env python
"""Scene chain: wait gate -> run batch -> if blocked_manual, auto-select -> rerun, until done."""
import subprocess, sys, time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GATE = Path("F:/dsh-tmp/scene-controlnet-go.flag")
STATE = Path("F:/dsh-tmp/pipeline/scene-ground-controlnet")
LOG = Path("F:/dsh-tmp/pipeline/auto-scene-chain.log")

def log(m):
    line = "[%s] %s" % (datetime.now().strftime("%H:%M:%S"), m)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line, flush=True)

def run():
    cmd = [sys.executable, "-u", str(ROOT / "pipeline/runner.py"),
           "--batch", str(ROOT / "pipeline/batches/scene-ground-controlnet.json"),
           "--max-hours", "4"]
    p = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
    return p.returncode, (p.stdout or "") + (p.stderr or "")

log("scene chain waiting for gate")
while not GATE.exists():
    time.sleep(120)
log("gate found; run batch")
for attempt in range(1, 4):
    rc, out = run()
    log("attempt %d rc=%d tail=%s" % (attempt, rc, out.strip().splitlines()[-1] if out.strip() else ""))
    if (STATE / "done.flag").exists():
        log("scene batch done"); break
    if rc == 3:  # blocked_manual
        subprocess.run([sys.executable, str(ROOT / "pipeline/auto_select_scene.py")], cwd=str(ROOT))
        log("auto-selection written; rerun")
        continue
    break
log("scene chain exit")
