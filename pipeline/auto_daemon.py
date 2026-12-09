#!/usr/bin/env python
"""Unattended batch daemon: runs queued pipeline batches in order, no LLM in the loop.

Queue file: pipeline/queue.json
  {"entries": [
     {"id": "icons-i1", "batch": "pipeline/batches/icons-i1-cloud.json",
      "gate": "F:/dsh-tmp/items-i1-ready.flag", "requires_gpu": false,
      "enabled": true}
  ]}
State: pipeline/auto-status.json (append history, current entry, exit codes).
Rules:
  * an entry runs only if enabled and gate_flag exists (or gate is null);
  * GPU entries wait while ComfyUI queue is non-empty;
  * a failed batch (exit != 0) is recorded in exceptions and the daemon continues
    with the next entry unless stop_on_failure is set;
  * every batch writes its own report/flag via pipeline/report.py.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUEUE = ROOT / "pipeline/queue.json"
STATUS = ROOT / "pipeline/auto-status.json"
LOG = Path("F:/dsh-tmp/pipeline/auto-daemon.log")
COMFY = "http://127.0.0.1:8188"


def log(msg: str) -> None:
    line = "[%s] %s" % (datetime.now().strftime("%H:%M:%S"), msg)
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save(path: Path, doc) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")


def queue_busy() -> bool:
    try:
        with urllib.request.urlopen(COMFY + "/queue", timeout=5) as r:
            d = json.loads(r.read().decode())
        return bool(d.get("queue_running") or d.get("queue_pending"))
    except Exception:
        return False


def main() -> int:
    q = load(QUEUE, {"entries": []})
    st = load(STATUS, {"history": [], "current": None})
    entries = q.get("entries", [])
    stop_on_failure = bool(q.get("stop_on_failure", False))
    if not entries:
        log("queue empty")
        return 0
    for e in entries:
        if not e.get("enabled", True):
            continue
        host = e.get("host", "gate")
        gate = Path(e["gate"]) if e.get("gate") else None
        if gate and not gate.exists():
            log("skip %s (gate missing: %s)" % (e["id"], gate))
            continue
        batch = ROOT / e["batch"]
        if not batch.exists():
            log("skip %s (batch missing: %s)" % (e["id"], batch))
            continue
        if e.get("requires_gpu") and queue_busy():
            log("wait %s (GPU busy)" % e["id"])
            st["current"] = {"id": e["id"], "state": "waiting_gpu",
                             "at": datetime.now().isoformat(timespec="seconds")}
            save(STATUS, st)
            return 0
        cmd = [sys.executable, "-u", str(ROOT / "pipeline/runner.py"),
               "--batch", str(batch), "--max-hours", str(e.get("max_hours", 6))]
        log("run %s: %s" % (e["id"], " ".join(cmd[1:])))
        st["current"] = {"id": e["id"], "state": "running",
                         "at": datetime.now().isoformat(timespec="seconds")}
        save(STATUS, st)
        proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
        rec = {"id": e["id"], "rc": proc.returncode,
               "at": datetime.now().isoformat(timespec="seconds"),
               "tail": (proc.stdout or proc.stderr or "")[-1500:]}
        st.setdefault("history", []).append(rec)
        st["current"] = None
        save(STATUS, st)
        log("done %s rc=%d" % (e["id"], proc.returncode))
        if proc.returncode != 0 and stop_on_failure:
            return proc.returncode
    log("queue pass complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
