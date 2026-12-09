#!/usr/bin/env python
"""Run a pipeline batch with a tiny stdout (keeps agent context small)."""
import subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
args = sys.argv[1:]
if not args:
    print("usage: run_batch_quiet.py <batch> [--max-hours N]")
    sys.exit(2)
batch = args[0]
max_hours = "6"
for i, a in enumerate(args):
    if a == "--max-hours" and i + 1 < len(args):
        max_hours = args[i + 1]
cmd = [sys.executable, "-u", str(ROOT / "pipeline/runner.py"), "--batch", batch, "--max-hours", max_hours]
proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
out = (proc.stdout or "") + (proc.stderr or "")
lines = [ln for ln in out.splitlines() if ln.strip()]
keep = lines[-25:]
print("runner rc=%d  lines=%d" % (proc.returncode, len(lines)))
for ln in keep:
    print(ln[:300])
print("LOG: see state_dir/runner.log and report.md")
sys.exit(proc.returncode)
