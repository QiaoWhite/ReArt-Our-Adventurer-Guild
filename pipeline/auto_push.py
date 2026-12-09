#!/usr/bin/env python
"""Auto-commit + push repo changes periodically (data safety; user request)."""
import subprocess, time
from datetime import datetime
from pathlib import Path

REPO = Path(r"F:/Program Files/Steam/steamapps/common/Our Adventurer Guild/GuildRepaint")
LOG = Path("F:/dsh-tmp/pipeline/autopush.log")
INTERVAL = 900

def sh(cmd):
    p = subprocess.run(cmd, cwd=str(REPO), capture_output=True, text=True)
    return p.returncode, (p.stdout or "") + (p.stderr or "")

def log(msg):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    line = "[%s] %s" % (datetime.now().strftime("%H:%M:%S"), msg)
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")

while True:
    try:
        rc, out = sh(["git", "status", "--porcelain"])
        if rc == 0 and out.strip():
            sh(["git", "add", "-A"])
            msg = "auto: checkpoint %s" % datetime.now().strftime("%Y-%m-%d %H:%M")
            rc, out = sh(["git", "commit", "-q", "-m", msg])
            log("commit rc=%d %s" % (rc, out.strip()[:120]))
            rc, out = sh(["git", "push", "origin", "main"])
            log("push rc=%d %s" % (rc, out.strip()[-200:]))
        else:
            log("clean")
    except Exception as e:
        log("error %r" % (e,))
    time.sleep(INTERVAL)
