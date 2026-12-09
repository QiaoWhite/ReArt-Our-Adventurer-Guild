#!/usr/bin/env python
"""Follow-up watcher: after monster-v2 batch finishes, open the scene ControlNet gate."""
import json, time
from datetime import datetime
from pathlib import Path

MON = Path("F:/dsh-tmp/pipeline/monster-v2")
GATE = Path("F:/dsh-tmp/scene-controlnet-go.flag")
LOG = Path("F:/dsh-tmp/pipeline/auto-followup.log")

def log(msg):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    line = "[%s] %s" % (datetime.now().strftime("%H:%M:%S"), msg)
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")

log("followup watcher start")
while True:
    try:
        done = (MON / "done.flag").exists()
        blocked = (MON / "blocked.flag").exists()
        if done and not GATE.exists():
            GATE.write_text("scene controlnet go (auto follow-up after monster-v2)\n", encoding="utf-8")
            log("monster done -> wrote scene gate")
            break
        if blocked:
            log("monster blocked.flag present; releasing scene gate after 10 min grace")
            time.sleep(600)
            if not GATE.exists():
                GATE.write_text("scene controlnet go (monster blocked)\n", encoding="utf-8")
                log("wrote scene gate after blocked grace")
            break
    except Exception as e:
        log("err %r" % (e,))
    time.sleep(120)
log("followup watcher exit")
