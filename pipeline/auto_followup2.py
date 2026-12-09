#!/usr/bin/env python
"""Wait for monster-v2 batch completion (done.flag), then open the scene gate. Ignores stale blocked.flag."""
import time
from datetime import datetime
from pathlib import Path

MON = Path("F:/dsh-tmp/pipeline/monster-v2")
GATE = Path("F:/dsh-tmp/scene-controlnet-go.flag")
LOG = Path("F:/dsh-tmp/pipeline/auto-followup2.log")

def log(m):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    line = "[%s] %s" % (datetime.now().strftime("%H:%M:%S"), m)
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")

log("followup2 start")
while True:
    try:
        if (MON / "done.flag").exists():
            if not GATE.exists():
                GATE.write_text("scene controlnet go (monster-v2 done)\n", encoding="utf-8")
                log("monster done -> scene gate written")
            break
        status = (MON / "status.json")
        if status.exists():
            try:
                import json
                d = json.loads(status.read_text(encoding="utf-8"))
                counts = d.get("counts") or {}
                if counts.get("failed", 0) and not any((MON / f).exists() for f in ("runner.lock",)):
                    pass
            except Exception:
                pass
    except Exception as e:
        log("err %r" % (e,))
    time.sleep(180)
log("followup2 exit")
