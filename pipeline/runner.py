#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""GuildRepaint 声明式任务图执行器（pipeline/runner.py）.

设计原则
  * 一个 batch = 一个 tasks.json；任务是纯声明（cmd/args/deps/gate/outputs/retries/timeout/ram）。
  * 串行执行；每完成一个任务原子写 status.json；断点续跑用 --resume。
  * 机械可判定的事情全部交给脚本；LLM 只在 manual 里程碑（selection file）介入。
  * 任何长任务失败 → 重试 → 失败则停止下游；日志、退出码、状态可回溯。

退出码
  0  PASS（含仅有警告）        1  任务失败            2  QA/验收失败（report 判定 BLOCKED）
  3  gate_flag 缺失（GPU/前置） 4  等待人工里程碑选择    5  RAM guard 触发
  6  超出 --max-hours           7  PARTIAL（允许失败的环节失败，其余完成）

用法
  python pipeline/runner.py --batch pipeline/batches/monster-v2.json --dry-run
  python pipeline/runner.py --batch pipeline/batches/scene-split-cpu.json --resume
"""
from __future__ import annotations

import argparse
import glob as _glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

VERSION = "1.0.0"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]  # .../Our Adventurer Guild
PY = sys.executable or "python"

EXIT_PASS = 0
EXIT_FAIL = 1
EXIT_QA = 2
EXIT_GATE = 3
EXIT_MANUAL = 4
EXIT_RAM = 5
EXIT_DEADLINE = 6
EXIT_PARTIAL = 7

TASK_TYPES = {"cmd", "python", "shell", "qa", "prompt", "manual", "noop", "generate"}
RUNNABLE_TYPES = {"cmd", "python", "shell", "qa", "prompt", "noop", "generate"}


# --------------------------------------------------------------------------- io

def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def read_json(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, obj) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def sha256_file(path) -> str:
    p = Path(path)
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def file_info(path, hash_limit_mb=512) -> dict:
    p = Path(path)
    try:
        st = p.stat()
    except OSError:
        return {"path": str(p), "exists": False}
    rec = {"path": str(p), "exists": True, "bytes": st.st_size,
           "mtime": datetime.fromtimestamp(st.st_mtime).astimezone().isoformat(timespec="seconds")}
    if st.st_size <= hash_limit_mb * 1024 * 1024:
        rec["sha256"] = sha256_file(p)
    else:
        rec["sha256"] = None
        rec["hash_skipped"] = "size>%dMB" % hash_limit_mb
    return rec


def tail_text(path, limit=4000) -> str:
    try:
        with Path(path).open("r", encoding="utf-8", errors="replace") as fh:
            data = fh.read()
        return data[-limit:]
    except OSError:
        return ""


# ------------------------------------------------------------------ environment

def ram_snapshot() -> dict:
    try:
        import psutil
        vm = psutil.virtual_memory()
        return {"source": "psutil", "total_gb": round(vm.total / 2 ** 30, 2),
                "available_gb": round(vm.available / 2 ** 30, 2),
                "used_frac": round(vm.percent / 100.0, 4)}
    except Exception:
        pass
    try:
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
        total = stat.ullTotalPhys / 2 ** 30
        avail = stat.ullAvailPhys / 2 ** 30
        return {"source": "win32", "total_gb": round(total, 2), "available_gb": round(avail, 2),
                "used_frac": round(1.0 - avail / total, 4) if total else 0.0}
    except Exception:
        return {"source": "unknown", "total_gb": None, "available_gb": None, "used_frac": None}


def ram_guard_spec(task, defaults) -> dict:
    raw = task.get("ram_guard", defaults.get("ram_guard"))
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return raw
    return {"max_used_frac": float(raw)}


def check_ram(spec: dict) -> tuple[bool, dict]:
    snap = ram_snapshot()
    if not spec or snap.get("used_frac") is None:
        return True, snap
    ok = True
    if "max_used_frac" in spec and snap["used_frac"] > float(spec["max_used_frac"]):
        ok = False
    if "min_free_gb" in spec and snap["available_gb"] is not None \
            and snap["available_gb"] < float(spec["min_free_gb"]):
        ok = False
    return ok, snap


def normalize_slash(p) -> str:
    return str(p).replace("\\", "/")


# ------------------------------------------------------------------ path vars

VAR_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


def deep_expand(obj, variables: dict):
    if isinstance(obj, str):
        def repl(m):
            key = m.group(1)
            return str(variables[key]) if key in variables else m.group(0)
        return VAR_RE.sub(repl, obj)
    if isinstance(obj, list):
        return [deep_expand(v, variables) for v in obj]
    if isinstance(obj, dict):
        return {k: deep_expand(v, variables) for k, v in obj.items()}
    return obj


def expand_path_str(text: str, variables: dict) -> str:
    out = str(text)
    for k, v in variables.items():
        out = out.replace("{%s}" % k, str(v))
    out = os.path.expanduser(os.path.expandvars(out))
    return out


# ------------------------------------------------------------------ DAG

class BatchError(Exception):
    pass


def load_batch(path: Path) -> dict:
    path = Path(path).resolve()
    try:
        batch = read_json(path)
    except Exception as exc:
        raise BatchError("cannot read batch %s: %r" % (path, exc))
    if not isinstance(batch, dict) or not batch.get("tasks"):
        raise BatchError("batch must be an object with a non-empty 'tasks' list")
    batch.setdefault("id", path.stem)
    batch.setdefault("defaults", {})
    batch.setdefault("report", {})
    batch["_file"] = str(path)
    batch["_dir"] = str(path.parent)
    batch["_sha256"] = sha256_file(path)
    tasks = batch["tasks"]
    seen = set()
    for i, t in enumerate(tasks):
        if not isinstance(t, dict) or not t.get("id"):
            raise BatchError("task #%d has no id" % (i + 1))
        tid = t["id"]
        if tid in seen:
            raise BatchError("duplicate task id: %s" % tid)
        seen.add(tid)
        t.setdefault("type", "python" if t.get("script") else ("cmd" if t.get("cmd") else "noop"))
        if t["type"] not in TASK_TYPES:
            raise BatchError("task %s: unknown type %r" % (tid, t["type"]))
        t.setdefault("deps", [])
        if not isinstance(t["deps"], list):
            raise BatchError("task %s: deps must be a list" % tid)
    for t in tasks:
        for dep in t["deps"]:
            if dep not in seen:
                raise BatchError("task %s depends on unknown task %r" % (t["id"], dep))
    # cycle detection (Kahn)
    indeg = {t["id"]: len(t["deps"]) for t in tasks}
    by_id = {t["id"]: t for t in tasks}
    queue = [tid for tid, d in indeg.items() if d == 0]
    order = []
    while queue:
        tid = queue.pop(0)
        order.append(tid)
        for t in tasks:
            if tid in t["deps"]:
                indeg[t["id"]] -= 1
                if indeg[t["id"]] == 0:
                    queue.append(t["id"])
    if len(order) != len(tasks):
        cyc = sorted(tid for tid, d in indeg.items() if d > 0)
        raise BatchError("dependency cycle among: %s" % ", ".join(cyc))
    batch["_order"] = order
    batch["_by_id"] = by_id
    return batch


def task_outputs_patterns(task, variables) -> list[str]:
    raw = task.get("outputs") or []
    if isinstance(raw, str):
        raw = [raw]
    return [expand_path_str(p, variables) for p in raw]


def outputs_status(patterns: list[str], hash_files: bool = False) -> dict:
    recs = []
    all_present = True
    for pat in patterns:
        matches = _glob.glob(pat, recursive=True)
        hits = []
        for m in matches:
            p = Path(m)
            if p.is_file():
                hits.append(file_info(p) if hash_files else {"path": str(p), "exists": True,
                                                             "bytes": p.stat().st_size})
        if not hits and Path(pat).is_file():
            p = Path(pat)
            hits.append(file_info(p) if hash_files else {"path": str(p), "exists": True,
                                                         "bytes": p.stat().st_size})
        if not hits:
            all_present = False
            recs.append({"pattern": pat, "present": False, "matches": []})
        else:
            recs.append({"pattern": pat, "present": True, "matches": hits})
    return {"present": all_present, "patterns": recs}


def check_gate(gate, variables) -> dict:
    if not gate:
        return {"ok": True, "missing": [], "flags": []}
    flags = gate if isinstance(gate, list) else [gate]
    flags = [expand_path_str(f, variables) for f in flags]
    missing = [f for f in flags if not Path(f).is_file()]
    return {"ok": not missing, "missing": missing, "flags": flags}


def foreach_items(task, variables) -> list[dict]:
    fe = task.get("foreach")
    if not fe:
        return [{"variables": dict(variables), "unit": None}]
    pattern = expand_path_str(fe.get("glob", ""), variables)
    matches = sorted(_glob.glob(pattern, recursive=True))
    if fe.get("filter"):
        rx = re.compile(fe["filter"])
        matches = [m for m in matches if rx.search(m)]
    if fe.get("limit"):
        matches = matches[: int(fe["limit"])]
    items = []
    for i, m in enumerate(matches):
        p = Path(m)
        stem = p.stem
        for suf in (fe.get("stem_suffixes") or []):
            if stem.endswith(suf):
                stem = stem[: -len(suf)]
        v = dict(variables)
        v.update({"item": normalize_slash(p), "stem": stem, "name": p.name,
                  "parent": normalize_slash(p.parent), "parent_name": p.parent.name,
                  "index": str(i + 1), "i": str(i)})
        items.append({"variables": v, "unit": normalize_slash(p), "index": i, "stem": stem})
    if not items and not fe.get("allow_empty"):
        raise BatchError("task %s: foreach matched no files (%s)" % (task["id"], pattern))
    return items


def task_argv(task, variables, item: dict | None = None) -> list[str]:
    ttype = task["type"]
    args = [str(a) for a in deep_expand(task.get("args") or [], variables)]
    if task.get("args_extra"):
        args += [str(a) for a in deep_expand(task["args_extra"], variables)]
    if ttype == "python":
        script = task.get("script") or task.get("cmd")
        if not script:
            raise BatchError("python task %s needs 'script'" % task["id"])
        return [PY, expand_path_str(script, variables)] + args
    if ttype == "cmd":
        cmd = task.get("cmd")
        if not cmd:
            raise BatchError("cmd task %s needs 'cmd'" % task["id"])
        return [expand_path_str(str(cmd), variables)] + args
    if ttype == "shell":
        cmd = task.get("cmd")
        if not cmd:
            raise BatchError("shell task %s needs 'cmd'" % task["id"])
        line = expand_path_str(str(cmd), variables)
        if args:
            line = line + " " + " ".join(args)
        return [line]
    if ttype == "qa":
        return build_qa_argv(task, variables)
    if ttype == "prompt":
        return build_prompt_argv(task, variables)
    if ttype == "generate":
        return build_generate_argv(task, variables)
    return []


def _argpair(flag: str, value) -> list[str]:
    if value is None:
        return []
    s = str(value)
    if s.startswith("-"):
        return ["%s=%s" % (flag, s)]
    return [flag, s]


def build_qa_argv(task, variables) -> list[str]:
    p = deep_expand(task.get("params") or {}, variables)
    if not p.get("stage") or not p.get("out"):
        raise BatchError("qa task %s needs params.stage and params.out" % task["id"])
    argv = [PY, str(HERE / "qa.py"), "--stage", str(p["stage"]), "--out", expand_path_str(str(p["out"]), variables)]
    for key, flag in (("images", "--images"), ("stage_report", "--stage-report"),
                      ("sheet_images", "--sheet-images")):
        vals = p.get(key) or []
        if isinstance(vals, str):
            vals = [vals]
        if vals:
            argv.append(flag)
            argv.extend(expand_path_str(str(v), variables) for v in vals)
    for key, flag in (("ref", "--ref"), ("pairs_file", "--pairs-file")):
        if p.get(key):
            argv += _argpair(flag, expand_path_str(str(p[key]), variables))
    for key, flag in (("image_strip", "--image-strip"), ("ref_suffix", "--ref-suffix"),
                      ("thresholds", "--thresholds"), ("thresholds_override", "--thresholds-override"),
                      ("fail_mode", "--fail-mode"), ("title", "--title")):
        if p.get(key) is not None:
            argv += _argpair(flag, expand_path_str(str(p[key]), variables))
    if p.get("ranking"):
        argv.append("--ranking")
    return argv


def build_prompt_argv(task, variables) -> list[str]:
    p = deep_expand(task.get("params") or {}, variables)
    argv = [PY, str(HERE / "prompt_lib.py")]
    if p.get("mode") in ("render", "emit", "list", "check"):
        argv.append("--" + p["mode"])
    if p.get("set"):
        argv += ["--set", str(p["set"])]
    if p.get("card"):
        argv += ["--card", str(p["card"])]
    if p.get("out"):
        argv += ["--out", expand_path_str(str(p["out"]), variables)]
    if p.get("format"):
        argv += ["--format", str(p["format"])]
    for k in ("var", "vars", "matrix"):
        vals = p.get(k) or []
        if isinstance(vals, str):
            vals = [vals]
        for v in vals:
            argv += ["--" + k, expand_path_str(str(v), variables)]
    return argv


def build_generate_argv(task, variables) -> list[str]:
    """type=generate：把展开后的 params 落成 task spec，交给 providers/generate_task.py。

    分层：provider 选择 / fallback / 预算闸门 / 成本台账 / QA 都在 pipeline/providers，
    runner 只负责把声明写成文件并调度进程（保持 runner 薄，dry-run 也能看到完整 argv）。
    """
    p = deep_expand(task.get("params") or {}, variables)
    if not isinstance(p, dict) or not p:
        raise BatchError("generate task %s needs params (asset_class/out_dir)" % task["id"])
    if not p.get("asset_class"):
        raise BatchError("generate task %s needs params.asset_class" % task["id"])
    state_dir = Path(variables.get("state_dir") or ".")
    spec_path = state_dir / "tasks" / (sanitize(task["id"]) + ".generate.json")
    spec = dict(p)
    spec.setdefault("schema", "guildrepaint.providers.task/1")
    spec.setdefault("id", task["id"])
    spec.setdefault("task_id", task["id"])
    spec["state_dir"] = str(state_dir)
    write_json(spec_path, spec)
    argv = [PY, str(HERE / "providers" / "generate_task.py"), "--task-file", str(spec_path)]
    if p.get("dry_run"):
        argv.append("--dry-run")
    if p.get("allow_network"):
        argv.append("--allow-network")
    if p.get("budget_cny") is not None:
        argv += ["--budget-cny", str(p["budget_cny"])]
    return argv


def attach_generate_manifest(task, variables, rec: dict) -> None:
    """把 generate 任务产出的 manifest/QA 挂到 task 记录上，让 report.py 能列出 QA。

    generate_task.py 已经跑过 qa.py；这里只读取结果，不重复执行。
    """
    p = deep_expand(task.get("params") or {}, variables)
    raw = p.get("out_dir")
    if not raw:
        return
    out_dir = Path(expand_path_str(str(raw), variables))
    manifest_path = out_dir / "manifest.json"
    rec["generate"] = {"manifest": str(manifest_path)}
    try:
        manifest = read_json(manifest_path)
    except Exception as exc:
        rec["generate"]["manifest_error"] = repr(exc)
        return
    qa_cfg = manifest.get("qa") or {}
    counts = manifest.get("counts") or {}
    rec["generate"].update({"run_id": manifest.get("run_id"), "mode": manifest.get("mode"),
                            "route": (manifest.get("route") or {}).get("chain_key"),
                            "counts": counts, "cost": manifest.get("cost") or {}})
    rec["qa"] = {"out": str(out_dir / "qa"),
                 "metrics": qa_cfg.get("metrics"),
                 "exceptions": qa_cfg.get("exceptions"),
                 "contact_sheet": qa_cfg.get("contact_sheet"),
                 "verdict": qa_cfg.get("verdict"),
                 "failures": counts.get("QA_FAIL", 0),
                 "warnings": None}


# ------------------------------------------------------------------ process

def kill_tree(proc: subprocess.Popen) -> None:
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           capture_output=True, text=True, timeout=30)
        else:
            import signal
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def run_process(argv: list[str], cwd: Path, timeout_s: float, log_path: Path, env_extra: dict | None = None,
                shell: bool = False) -> dict:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.setdefault("PYTHONUNBUFFERED", "1")
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    if env_extra:
        env.update({str(k): str(v) for k, v in env_extra.items()})
    t0 = time.time()
    with log_path.open("w", encoding="utf-8", errors="replace") as fh:
        fh.write("# " + now_iso() + "  " + " ".join(argv) + "\n")
        fh.write("# cwd: %s\n\n" % cwd)
        fh.flush()
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
        try:
            proc = subprocess.Popen(argv if not shell else argv[0], cwd=str(cwd), shell=shell,
                                    stdout=fh, stderr=subprocess.STDOUT,
                                    env=env, creationflags=flags)
        except FileNotFoundError as exc:
            return {"exit": 127, "timed_out": False, "seconds": 0.0, "log": str(log_path),
                    "error": "executable not found: %r" % (exc,), "tail": ""}
        except Exception as exc:
            return {"exit": 126, "timed_out": False, "seconds": 0.0, "log": str(log_path),
                    "error": repr(exc), "tail": ""}
        timed_out = False
        try:
            rc = proc.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            kill_tree(proc)
            try:
                rc = proc.wait(timeout=60)
            except Exception:
                rc = -9
    return {"exit": int(rc), "timed_out": timed_out, "seconds": round(time.time() - t0, 2),
            "log": str(log_path), "error": None, "tail": tail_text(log_path, 3000)}


# ------------------------------------------------------------------ status

class State:
    def __init__(self, batch: dict, state_dir: Path, dry_run: bool, resume: bool):
        self.batch = batch
        self.dir = state_dir
        self.dry_run = dry_run
        self.resume = resume
        self.status_file = state_dir / "status.json"
        self.lock_file = state_dir / "runner.lock"
        self.status = {}
        self.variables = {
            "root": normalize_slash(ROOT),
            "workspace": normalize_slash(ROOT),
            "pipeline_dir": normalize_slash(HERE),
            "batch_dir": normalize_slash(Path(batch["_file"]).parent),
            "state_dir": normalize_slash(state_dir),
            "batch_id": batch.get("id", ""),
            "batch_file": normalize_slash(batch["_file"]),
            "python": PY,
        }

    def fresh_status(self) -> dict:
        return {
            "schema": "guildrepaint.pipeline.status/1",
            "runner_version": VERSION,
            "batch": {"id": self.batch.get("id"), "file": self.batch["_file"],
                      "sha256": self.batch["_sha256"]},
            "state_dir": str(self.dir),
            "mode": "dry-run" if self.dry_run else "run",
            "resume": self.resume,
            "started_at": now_iso(),
            "updated_at": now_iso(),
            "finished_at": None,
            "max_hours": None,
            "deadline": None,
            "tasks": {},
            "gates": {},
            "summary": {},
            "report": {},
            "exit_code": None,
        }

    def load(self):
        if self.resume and self.status_file.is_file():
            try:
                prev = read_json(self.status_file)
            except Exception:
                prev = None
            if prev and prev.get("batch", {}).get("sha256") == self.batch["_sha256"]:
                self.status = prev
                self.status.setdefault("tasks", {})
                return
            print("[resume] previous status missing or batch changed -> fresh run")
        self.status = self.fresh_status()

    def write(self):
        if self.dry_run:
            return
        self.status["updated_at"] = now_iso()
        write_json(self.status_file, self.status)

    def acquire_lock(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        if self.lock_file.is_file():
            try:
                old = read_json(self.lock_file)
                pid = int(old.get("pid", -1))
            except Exception:
                pid = -1
            alive = False
            if pid > 0:
                try:
                    import psutil
                    alive = psutil.pid_exists(pid)
                except Exception:
                    try:
                        os.kill(pid, 0)
                        alive = True
                    except OSError:
                        alive = False
            if alive and pid != os.getpid():
                raise BatchError("another runner holds the lock: %s (pid %s)" % (self.lock_file, pid))
        write_json(self.lock_file, {"pid": os.getpid(), "started_at": now_iso(), "batch": self.batch.get("id")})

    def release_lock(self):
        try:
            if self.lock_file.is_file():
                rec = read_json(self.lock_file)
                if int(rec.get("pid", -1)) == os.getpid():
                    self.lock_file.unlink()
        except Exception:
            pass


# ------------------------------------------------------------------ task execution

def task_deadline_ok(deadline, timeout_s):
    if deadline is None:
        return True, timeout_s
    left = deadline - time.time()
    if left <= 1:
        return False, 0
    return True, min(timeout_s, left)


def task_record_base(task, variables, state) -> dict:
    return {
        "id": task["id"],
        "type": task["type"],
        "deps": task.get("deps", []),
        "gate_flag": task.get("gate_flag"),
        "skip_if_exists": bool(task.get("skip_if_exists")),
        "timeout_s": None,
        "attempts": [],
        "units": [],
        "outputs": {},
        "status": None,
        "started_at": None,
        "ended_at": None,
        "seconds": 0.0,
        "error": None,
        "error_kind": None,
        "log": None,
    }


def execute_task(task, state, deadline, defaults) -> dict:
    batch = state.batch
    variables = state.variables
    rec = task_record_base(task, variables, state)
    task_id = task["id"]
    rec["timeout_s"] = float(task.get("timeout_s", defaults.get("timeout_s", 3600)))
    rec["retries"] = int(task.get("retries", defaults.get("retries", 0)))
    cwd = Path(expand_path_str(task.get("cwd") or defaults.get("cwd") or str(ROOT), variables))
    env_extra = task.get("env") or {}
    ram_spec = ram_guard_spec(task, defaults)
    t_start = time.time()

    # dependencies are evaluated by the caller before execute_task
    gate = check_gate(task.get("gate_flag"), variables)
    rec["gate"] = gate
    if not gate["ok"]:
        rec.update({"status": "blocked_gate", "ended_at": now_iso(), "seconds": 0.0,
                    "error": "gate flag missing: %s" % ", ".join(gate["missing"]),
                    "error_kind": "gate"})
        return rec

    # manual milestone: no process, only a file produced by a human/LLM reviewer
    if task["type"] == "manual":
        params = deep_expand(task.get("params") or {}, variables)
        sel = params.get("selection_file")
        hint = params.get("hint_file")
        rec["manual"] = {"selection_file": sel, "hint_file": hint,
                         "instruction": params.get("instruction", "")}
        if not sel:
            rec.update({"status": "blocked_manual", "error": "manual task has no selection_file",
                        "error_kind": "manual"})
            return rec
        p = Path(expand_path_str(sel, variables))
        rec["manual"]["selection_file"] = str(p)
        if hint:
            rec["manual"]["hint_file"] = expand_path_str(hint, variables)
        if not p.is_file():
            rec.update({"status": "blocked_manual", "ended_at": now_iso(),
                        "error": "manual selection missing: %s" % p,
                        "error_kind": "manual"})
            return rec
        try:
            data = read_json(p)
        except Exception as exc:
            rec.update({"status": "blocked_manual", "ended_at": now_iso(),
                        "error": "selection file unreadable: %r" % (exc,), "error_kind": "manual"})
            return rec
        missing = [k for k in (params.get("required_keys") or []) if not data.get(k)]
        if missing:
            rec.update({"status": "blocked_manual", "ended_at": now_iso(),
                        "error": "selection file missing keys: %s" % ", ".join(missing),
                        "error_kind": "manual"})
            return rec
        exports = {}
        for key, var in (params.get("exports") or {}).items():
            if key in data and isinstance(var, str):
                exports[var] = str(data[key])
                state.variables[var] = str(data[key])
        rec.update({"status": "ok", "started_at": now_iso(), "ended_at": now_iso(), "seconds": 0.0,
                    "outputs": {"selection": file_info(p)}, "exports": exports})
        return rec

    # RAM guard (wait loop, then defer)
    if ram_spec:
        wait_s = float(ram_spec.get("wait_s", defaults.get("ram_wait_s", 300)))
        t0 = time.time()
        while True:
            ok, snap = check_ram(ram_spec)
            rec["ram"] = {"spec": ram_spec, "snapshot": snap}
            if ok:
                break
            if time.time() - t0 >= wait_s:
                rec.update({"status": "blocked_ram", "ended_at": now_iso(),
                            "error": "RAM guard: %s > %s (waited %ss)" % (
                                snap.get("used_frac"), ram_spec.get("max_used_frac"), int(wait_s)),
                            "error_kind": "ram"})
                return rec
            time.sleep(10)

    # foreach expansion
    try:
        units = foreach_items(task, variables)
    except BatchError as exc:
        rec.update({"status": "failed", "ended_at": now_iso(), "error": str(exc),
                    "error_kind": "foreach"})
        return rec
    if task.get("foreach"):
        rec["foreach"] = {"glob": task["foreach"].get("glob"), "units": len(units)}

    overall_ok = True
    deadline_hit = False
    ran_any = False
    unit_records = []
    for unit in units:
        uvars = unit["variables"]
        if unit.get("unit"):
            pn = unit["variables"].get("parent_name") or ""
            unit_tag = "_" + sanitize((pn + "_" if pn else "") + str(unit.get("stem", "")))
        else:
            unit_tag = ""
        unit_log_base = state.dir / "logs" / (sanitize(task_id + unit_tag))
        timeout_s = rec["timeout_s"]
        attempt = 0
        max_attempts = rec["retries"] + 1
        last = None
        while attempt < max_attempts:
            attempt += 1
            ok_dl, tmo = task_deadline_ok(deadline, timeout_s)
            if not ok_dl:
                deadline_hit = True
                last = {"exit": None, "timed_out": False, "seconds": 0.0,
                        "log": None, "error": "deadline exceeded", "tail": ""}
                break
            log_path = unit_log_base.with_name(unit_log_base.name + "_attempt%d.log" % attempt)
            t_unit = time.time()
            ran_any = True
            try:
                if task["type"] == "noop":
                    time.sleep(float(deep_expand(task.get("params") or {}, uvars).get("sleep_s", 0)))
                    last = {"exit": 0, "timed_out": False, "seconds": round(time.time() - t_unit, 2),
                            "log": None, "error": None, "tail": ""}
                else:
                    argv = task_argv(task, uvars, unit)
                    last = run_process(argv, cwd, tmo, log_path, env_extra,
                                       shell=(task["type"] == "shell"))
            except Exception as exc:
                last = {"exit": 125, "timed_out": False, "seconds": round(time.time() - t_unit, 2),
                        "log": str(log_path), "error": repr(exc), "tail": traceback.format_exc()[-2000:]}
            last["attempt"] = attempt
            if last.get("log") and Path(last["log"]).is_file():
                last["tail"] = tail_text(last["log"], 3000)

            # success also requires declared outputs
            out_check = {"present": True, "patterns": []}
            pats = task_outputs_patterns(task, uvars)
            if pats:
                out_check = outputs_status(pats)
            last["outputs_present"] = out_check["present"]
            if last.get("exit") == 0 and not last.get("timed_out") and out_check["present"]:
                break
            if last.get("exit") == 0 and not out_check["present"]:
                last["error"] = "declared outputs missing: %s" % ", ".join(
                    p["pattern"] for p in out_check["patterns"] if not p["present"])
            if attempt < max_attempts:
                time.sleep(min(30, 2 * attempt))
        unit_ok = last.get("exit") == 0 and not last.get("timed_out") and last.get("outputs_present")
        ur = {"unit": unit.get("unit"), "index": unit.get("index"), "attempts": attempt,
              "exit": last.get("exit"), "timed_out": last.get("timed_out"),
              "seconds": last.get("seconds"), "log": last.get("log"),
              "ok": unit_ok, "outputs_present": last.get("outputs_present")}
        if not unit_ok:
            ur["error"] = last.get("error") or "exit %s" % last.get("exit")
            overall_ok = False
        unit_records.append(ur)
        rec["attempts"].append({"unit": unit.get("unit"), "attempt": attempt,
                                "exit": last.get("exit"), "timed_out": last.get("timed_out"),
                                "seconds": last.get("seconds"), "log": last.get("log"),
                                "ok": unit_ok})
        if not unit_ok and not task.get("keep_going_units"):
            break

    rec["units"] = unit_records
    rec["deadline_hit"] = deadline_hit
    if overall_ok:
        rec["status"] = "ok"
    elif deadline_hit and not ran_any:
        rec["status"] = "skipped_deadline"
    elif any(u.get("timed_out") for u in unit_records):
        rec["status"] = "timed_out"
    else:
        rec["status"] = "failed"
    rec["started_at"] = datetime.fromtimestamp(t_start).astimezone().isoformat(timespec="seconds")
    rec["ended_at"] = now_iso()
    rec["seconds"] = round(time.time() - t_start, 2)
    if overall_ok:
        outs = []
        for unit in units:
            for pat in task_outputs_patterns(task, unit["variables"]):
                for m in _glob.glob(pat, recursive=True) or ([pat] if Path(pat).is_file() else []):
                    if Path(m).is_file():
                        outs.append(file_info(m))
        rec["outputs"] = outs
        if task["type"] == "qa":
            p = deep_expand(task.get("params") or {}, variables)
            out_dir = Path(expand_path_str(str(p.get("out")), variables))
            rec["qa"] = {"out": str(out_dir),
                         "metrics": str(out_dir / "metrics.json"),
                         "exceptions": str(out_dir / "exceptions.json"),
                         "contact_sheet": str(out_dir / "contact_sheet.png")}
            try:
                m = read_json(out_dir / "metrics.json")
                rec["qa"]["verdict"] = m.get("verdict")
                rec["qa"]["failures"] = (m.get("counts") or {}).get("failures")
                rec["qa"]["warnings"] = (m.get("counts") or {}).get("warnings")
                rec["qa"]["contact_sheets"] = m.get("contact_sheets") or ([rec["qa"]["contact_sheet"]]
                                                                          if rec["qa"].get("contact_sheet") else [])
            except Exception:
                rec["qa"]["verdict"] = None
        if task["type"] == "prompt":
            rec["prompts"] = [o["path"] for o in outs]
        if task["type"] == "generate":
            attach_generate_manifest(task, variables, rec)
    else:
        ended = [u for u in unit_records if not u["ok"]]
        u = ended[-1] if ended else {}
        rec["error"] = u.get("error") or "task failed"
        if any(x.get("timed_out") for x in unit_records):
            rec["error_kind"] = "timeout"
        elif task["type"] == "qa":
            rec["error_kind"] = "qa_fail"
        else:
            rec["error_kind"] = "process"
        rec["tail"] = "\n".join((x.get("tail") or "") for x in rec["attempts"][-1:])[-3000:]
        # generate_task.py writes manifest.json on 0/1/2/3 exits; keep route/counts/cost visible on failure too
        if task["type"] == "generate":
            attach_generate_manifest(task, variables, rec)
        # capture qa artifacts even on failure so report can explain
        if task["type"] == "qa":
            p = deep_expand(task.get("params") or {}, variables)
            out_dir = Path(expand_path_str(str(p.get("out")), variables))
            rec["qa"] = {"out": str(out_dir),
                         "metrics": str(out_dir / "metrics.json"),
                         "exceptions": str(out_dir / "exceptions.json"),
                         "contact_sheet": str(out_dir / "contact_sheet.png")}
            try:
                m = read_json(out_dir / "metrics.json")
                rec["qa"]["verdict"] = m.get("verdict")
                rec["qa"]["failures"] = (m.get("counts") or {}).get("failures")
                rec["qa"]["warnings"] = (m.get("counts") or {}).get("warnings")
                rec["qa"]["contact_sheets"] = m.get("contact_sheets") or ([rec["qa"]["contact_sheet"]]
                                                                          if rec["qa"].get("contact_sheet") else [])
            except Exception:
                rec["qa"]["verdict"] = None
    return rec


def sanitize(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(name))[:120]


# ------------------------------------------------------------------ planning

def plan_task(task, state, prev: dict | None) -> dict:
    variables = state.variables
    rec = task_record_base(task, variables, state)
    rec["timeout_s"] = float(task.get("timeout_s", state.batch.get("defaults", {}).get("timeout_s", 3600)))
    gate = check_gate(task.get("gate_flag"), variables)
    rec["gate"] = gate
    pats = task_outputs_patterns(task, variables)
    out = outputs_status(pats) if pats else {"present": True, "patterns": []}
    rec["outputs_present"] = out["present"]
    rec["outputs"] = out
    # build a representative argv for the plan (first foreach unit if applicable)
    units = [{"variables": variables}]
    if task.get("foreach"):
        try:
            units = foreach_items(task, variables)
            rec["foreach"] = {"glob": (task.get("foreach") or {}).get("glob"), "units": len(units)}
        except Exception as exc:
            # an empty foreach is expected while its upstream gate/manual step is still blocked;
            # it only becomes a config error after dependency propagation decides the task would run
            rec["foreach_pending_error"] = str(exc)
            rec["foreach"] = {"glob": (task.get("foreach") or {}).get("glob"), "units": 0,
                              "pending": True}
            units = []
    if units and not rec.get("foreach_pending_error"):
        try:
            first = units[0]
            rec["argv"] = task_argv(task, first["variables"], first) if task["type"] in RUNNABLE_TYPES else []
            if task["type"] in RUNNABLE_TYPES and task["type"] != "noop":
                rec["argv_text"] = " ".join(rec["argv"])
            else:
                rec["argv_text"] = ""
        except Exception as exc:
            rec["argv"] = []
            rec["argv_text"] = "<error: %r>" % (exc,)
            rec["config_error"] = repr(exc)
    # would-be status before deps are considered
    if rec.get("config_error"):
        rec["would_status"] = "failed"
    elif gate["ok"] is False:
        rec["would_status"] = "blocked_gate"
    elif prev and prev.get("status") in ("ok", "cached") and (not pats or out["present"]):
        rec["would_status"] = "cached"
    elif task.get("skip_if_exists") and out["present"] and pats:
        rec["would_status"] = "cached"
    elif task["type"] == "manual":
        p = deep_expand(task.get("params") or {}, variables)
        sel = p.get("selection_file")
        sp = Path(expand_path_str(sel, variables)) if sel else None
        rec["manual"] = {"selection_file": str(sp) if sp else None,
                         "hint_file": expand_path_str(p.get("hint_file"), variables) if p.get("hint_file") else None,
                         "instruction": p.get("instruction", "")}
        if not sp or not sp.is_file():
            rec["would_status"] = "blocked_manual"
        else:
            try:
                data = read_json(sp)
                missing = [k for k in (p.get("required_keys") or []) if not data.get(k)]
                rec["would_status"] = "blocked_manual" if missing else "run"
                if missing:
                    rec["manual"]["missing_keys"] = missing
                else:
                    planned = {}
                    for key, var in (p.get("exports") or {}).items():
                        if key in data and isinstance(var, str):
                            planned[var] = str(data[key])
                            state.variables[var] = str(data[key])
                    rec["manual"]["exports_planned"] = planned
            except Exception as exc:
                rec["would_status"] = "blocked_manual"
                rec["manual"]["parse_error"] = repr(exc)
    else:
        rec["would_status"] = "run"
    # validate python scripts exist before claiming a task is runnable
    if task["type"] == "python" and not rec.get("config_error"):
        script = task.get("script") or task.get("cmd")
        sp = Path(expand_path_str(str(script), variables))
        if not sp.is_file():
            rec["config_error"] = "python script not found: %s" % sp
            rec["would_status"] = "failed"
    return rec


def dry_run(batch, state: State, deadline_hours: float | None) -> int:
    state.dir.mkdir(parents=True, exist_ok=True)
    prev = {}
    if state.resume and state.status_file.is_file():
        try:
            prev_doc = read_json(state.status_file)
            if prev_doc.get("batch", {}).get("sha256") == batch["_sha256"]:
                prev = prev_doc.get("tasks", {})
        except Exception:
            prev = {}
    plan = []
    for tid in batch["_order"]:
        plan.append(plan_task(batch["_by_id"][tid], state, prev.get(tid)))
    # propagate dependency skips
    by_id = {p["id"]: p for p in plan}
    changed = True
    while changed:
        changed = False
        for p in plan:
            if p["would_status"] in ("run", "cached"):
                for dep in p["deps"]:
                    d = by_id.get(dep, {})
                    if d.get("would_status") not in ("ok", "cached", "run"):
                        p["would_status"] = "skipped_upstream"
                        p["dep_blocked_by"] = dep
                        changed = True
                        break
    for p in plan:
        if p.get("foreach_pending_error") and p["would_status"] == "run":
            p["config_error"] = p["foreach_pending_error"]
            p["would_status"] = "failed"
        elif p.get("foreach_pending_error"):
            p["foreach"]["pending"] = True
    counts = {}
    for p in plan:
        counts[p["would_status"]] = counts.get(p["would_status"], 0) + 1
    ram = ram_snapshot()
    doc = {
        "schema": "guildrepaint.pipeline.plan/1",
        "runner_version": VERSION,
        "batch": {"id": batch["id"], "file": batch["_file"], "sha256": batch["_sha256"]},
        "state_dir": str(state.dir),
        "dry_run": True,
        "created_at": now_iso(),
        "ram": ram,
        "max_hours": deadline_hours,
        "order": batch["_order"],
        "counts": counts,
        "tasks": plan,
    }
    out_plan = state.dir / "plan.json"
    write_json(out_plan, doc)

    print("=" * 100)
    print("GuildRepaint pipeline plan (DRY RUN) · %s" % batch["id"])
    print("batch : %s" % batch["_file"])
    print("sha256: %s" % batch["_sha256"])
    print("state : %s" % state.dir)
    print("RAM   : %s (used_frac=%s, avail=%s GB)" % (ram.get("source"), ram.get("used_frac"),
                                                      ram.get("available_gb")))
    if deadline_hours:
        print("limit : %.2f h" % deadline_hours)
    print("=" * 100)
    for i, p in enumerate(plan, 1):
        print("[%02d] %-24s type=%-7s status=%-16s deps=%s" % (
            i, p["id"], p["type"], p["would_status"], ",".join(p["deps"]) or "-"))
        if p.get("gate_flag"):
            g = p.get("gate") or {}
            print("     gate : %s -> %s" % (p.get("gate_flag"),
                                            "OK" if g.get("ok") else "MISSING: " + ", ".join(g.get("missing", []))))
        if p.get("foreach"):
            print("     foreach: %s (%d units)" % (p["foreach"]["glob"], p["foreach"]["units"]))
        if p.get("outputs_present") is not None and (p.get("outputs") or {}).get("patterns"):
            missing = [x["pattern"] for x in p["outputs"]["patterns"] if not x["present"]]
            if missing:
                print("     outputs missing: %s" % ", ".join(missing[:4]))
        if p.get("argvt_text"):
            pass
        if p.get("argv_text"):
            print("     cmd  : %s" % p["argv_text"])
        if p.get("config_error"):
            print("     ERROR: %s" % p["config_error"])
        if p.get("manual"):
            pass
        if p["type"] == "manual" and p.get("would_status") == "blocked_manual":
            print("     MANUAL: waiting for a reviewer to write the selection file")
    print("-" * 100)
    print("counts: " + ", ".join("%s=%d" % (k, v) for k, v in sorted(counts.items())))
    print("plan written: %s" % out_plan)
    print("note: dry-run never executes subprocesses; it validates the DAG, gates, caches and commands.")
    errors = [p["id"] for p in plan if p.get("config_error")]
    if errors:
        print("CONFIG ERRORS: %s" % ", ".join(errors))
        return EXIT_FAIL
    return EXIT_PASS


# ------------------------------------------------------------------ finalize

def summarize_status(state: State, finished: bool = True) -> dict:
    tasks = state.status.get("tasks", {})
    counts = {}
    for t in tasks.values():
        counts[t.get("status")] = counts.get(t.get("status"), 0) + 1
    failed = [t["id"] for t in tasks.values() if t.get("status") in ("failed", "timed_out")
              and not state.batch["_by_id"].get(t["id"], {}).get("allow_fail")]
    allowed_failed = [t["id"] for t in tasks.values() if t.get("status") in ("failed", "timed_out")
                      and state.batch["_by_id"].get(t["id"], {}).get("allow_fail")]
    qa_failed = [t["id"] for t in tasks.values() if t.get("error_kind") == "qa_fail"]
    gates = [t["id"] for t in tasks.values() if t.get("status") == "blocked_gate"]
    manual = [t["id"] for t in tasks.values() if t.get("status") == "blocked_manual"]
    ram = [t["id"] for t in tasks.values() if t.get("status") == "blocked_ram"]
    deadline = [t["id"] for t in tasks.values() if t.get("status") == "skipped_deadline"]
    ok = [t["id"] for t in tasks.values() if t.get("status") in ("ok", "cached")]
    if failed:
        verdict = "FAIL"
        code = EXIT_QA if qa_failed and len(qa_failed) == len(failed) else EXIT_FAIL
    elif gates:
        verdict, code = "BLOCKED_GATE", EXIT_GATE
    elif manual:
        verdict, code = "BLOCKED_MANUAL", EXIT_MANUAL
    elif ram:
        verdict, code = "BLOCKED_RAM", EXIT_RAM
    elif deadline:
        verdict, code = "DEADLINE", EXIT_DEADLINE
    elif allowed_failed:
        verdict, code = "PARTIAL", EXIT_PARTIAL
    else:
        verdict, code = "PASS", EXIT_PASS
    summary = {"verdict": verdict if finished else "RUNNING", "exit_code": code if finished else None,
               "counts": counts, "ok": ok, "failed": failed, "allowed_failed": allowed_failed,
               "qa_failed": qa_failed, "gate_blocked": gates, "manual_blocked": manual,
               "ram_blocked": ram, "deadline_skipped": deadline, "finished": finished}
    state.status["summary"] = summary
    return summary


def finalize(batch, state: State, report_enabled=True) -> int:
    summary = summarize_status(state, finished=True)
    state.status["finished_at"] = now_iso()
    state.status["exit_code"] = summary["exit_code"]
    state.write()
    if not report_enabled:
        return summary["exit_code"]
    # gather QA artifacts from the recorded task results
    metrics, exceptions, sheets = [], [], []
    for t in state.status.get("tasks", {}).values():
        qa = t.get("qa") or {}
        for key, bucket in (("metrics", metrics), ("exceptions", exceptions),
                            ("contact_sheet", sheets)):
            p = qa.get(key)
            if p and Path(p).is_file():
                bucket.append(p)
        for p in (qa.get("contact_sheets") or []):
            if p and Path(p).is_file() and p not in sheets:
                sheets.append(p)
    report_batch = batch.get("report") or {}
    report_py = HERE / "report.py"
    argv = [PY, str(report_py), "--batch", batch["_file"], "--state-dir", str(state.dir),
            "--title", str(report_batch.get("title") or batch.get("title") or batch["id"])]
    for m in metrics:
        argv += ["--metrics", m]
    for e in exceptions:
        argv += ["--exceptions", e]
    for s in sheets:
        argv += ["--contact-sheet", s]
    if report_batch.get("require_pass", True):
        argv.append("--require-pass")
    log = state.dir / "logs" / "_report.log"
    res = run_process(argv, ROOT, 600, log, {"PYTHONUTF8": "1"})
    state.status.setdefault("report", {})
    state.status["report"].update({
        "command": " ".join(argv), "exit": res.get("exit"), "log": res.get("log"),
        "seconds": res.get("seconds"), "tail": res.get("tail"),
        "report_md": str(state.dir / "report.md"),
        "done_flag": str(state.dir / "done.flag"),
        "blocked_flag": str(state.dir / "blocked.flag"),
    })
    if res.get("exit") not in (0, 2):
        # report crashed: surface as failure
        state.status["summary"]["verdict"] = "FAIL"
        state.status["summary"]["exit_code"] = EXIT_FAIL
        state.status["exit_code"] = EXIT_FAIL
        state.status["report"]["error"] = "report.py failed with exit %s" % res.get("exit")
        state.write()
        return EXIT_FAIL
    if res.get("exit") == 2:
        if summary["exit_code"] == EXIT_PASS:
            state.status["summary"]["verdict"] = "BLOCKED_QA"
            state.status["summary"]["exit_code"] = EXIT_QA
            state.status["exit_code"] = EXIT_QA
            state.write()
            return EXIT_QA
        # gate / manual / deadline / FAIL: keep the more specific pipeline exit code
        state.status["report"]["blocked"] = True
        state.write()
        return summary["exit_code"]
    state.write()
    return summary["exit_code"] if summary["exit_code"] == EXIT_PASS else summary["exit_code"]


# ------------------------------------------------------------------ main

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="GuildRepaint declarative pipeline runner")
    ap.add_argument("--batch", required=True, help="tasks.json batch file")
    ap.add_argument("--state-dir", default=None, help="runtime dir (default F:/dsh-tmp/pipeline/<batch-id>)")
    ap.add_argument("--resume", action="store_true", help="reuse previous status.json (same batch hash)")
    ap.add_argument("--dry-run", action="store_true", help="print the full plan, execute nothing")
    ap.add_argument("--max-hours", type=float, default=None, help="wall-clock budget for this run")
    ap.add_argument("--no-report", action="store_true", help="skip report.py finalisation")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    try:
        batch = load_batch(Path(args.batch))
    except BatchError as exc:
        print("BATCH ERROR: %s" % exc)
        return EXIT_FAIL
    batch_id = batch.get("id") or Path(args.batch).stem
    state_dir = Path(args.state_dir) if args.state_dir else Path("F:/dsh-tmp/pipeline") / batch_id
    state = State(batch, state_dir, args.dry_run, args.resume)
    max_hours = args.max_hours if args.max_hours is not None else batch.get("max_hours")
    state.variables["state_dir"] = normalize_slash(state_dir)

    if args.dry_run:
        return dry_run(batch, state, max_hours)

    try:
        state.acquire_lock()
    except BatchError as exc:
        print("LOCK ERROR: %s" % exc)
        return EXIT_FAIL
    try:
        state.load()
        state.status["mode"] = "run"
        state.status["resume"] = bool(args.resume)
        state.status["max_hours"] = max_hours
        started = time.time()
        deadline = started + max_hours * 3600 if max_hours else None
        state.status["deadline"] = datetime.fromtimestamp(deadline).astimezone().isoformat(timespec="seconds") \
            if deadline else None
        state.status["command"] = " ".join([PY] + sys.argv) if sys.argv else ""
        state.write()

        defaults = batch.get("defaults") or {}
        for tid in batch["_order"]:
            task = batch["_by_id"][tid]
            prev = state.status["tasks"].get(tid) or {}
            # ---- resume / cache -------------------------------------------------
            if prev.get("status") in ("ok", "cached"):
                pats = task_outputs_patterns(task, state.variables)
                if not pats or outputs_status(pats)["present"]:
                    prev["status"] = "cached"
                    prev["cached_from_previous_run"] = True
                    state.status["tasks"][tid] = prev
                    state.write()
                    if not args.quiet:
                        print("[cached] %s" % tid)
                    continue
            if task.get("skip_if_exists"):
                pats = task_outputs_patterns(task, state.variables)
                if pats:
                    st = outputs_status(pats, hash_files=True)
                    if st["present"]:
                        rec = task_record_base(task, state.variables, state)
                        rec.update({"status": "cached", "outputs": [m for p in st["patterns"]
                                                                   for m in p["matches"]],
                                    "ended_at": now_iso(), "seconds": 0.0,
                                    "note": "skip_if_exists: outputs already present"})
                        state.status["tasks"][tid] = rec
                        state.write()
                        if not args.quiet:
                            print("[cached] %s" % tid)
                        continue
            # ---- dependency gate --------------------------------------------------
            dep_bad = []
            for dep in task.get("deps", []):
                ds = (state.status["tasks"].get(dep) or {}).get("status")
                if ds not in ("ok", "cached"):
                    dep_bad.append("%s=%s" % (dep, ds))
            if dep_bad:
                rec = task_record_base(task, state.variables, state)
                rec.update({"status": "skipped_upstream", "ended_at": now_iso(),
                            "error": "dependency not ok: " + ", ".join(dep_bad),
                            "error_kind": "upstream"})
                state.status["tasks"][tid] = rec
                state.write()
                if not args.quiet:
                    print("[skip-upstream] %s (%s)" % (tid, rec["error"]))
                continue
            # ---- deadline ---------------------------------------------------------
            if deadline and time.time() >= deadline:
                rec = task_record_base(task, state.variables, state)
                rec.update({"status": "skipped_deadline", "ended_at": now_iso(),
                            "error": "max-hours exceeded", "error_kind": "deadline"})
                state.status["tasks"][tid] = rec
                state.write()
                if not args.quiet:
                    print("[deadline] %s" % tid)
                continue
            # ---- run --------------------------------------------------------------
            t0 = time.time()
            if not args.quiet:
                print("[run] %s (%s)" % (tid, task["type"]), flush=True)
            try:
                rec = execute_task(task, state, deadline, defaults)
            except Exception as exc:
                rec = task_record_base(task, state.variables, state)
                rec.update({"status": "failed", "ended_at": now_iso(), "error": repr(exc),
                            "error_kind": "runner_exception", "tail": traceback.format_exc()[-3000:]})
            if task.get("allow_fail") and rec.get("status") in ("failed", "timed_out"):
                rec["allowed_fail"] = True
            state.status["tasks"][tid] = rec
            state.write()
            if not args.quiet:
                print("[%s] %s  %.1fs%s" % (rec.get("status"), tid, time.time() - t0,
                                            ("  " + str(rec.get("error"))[:160]) if rec.get("error") else ""))
        # end for
        return finalize(batch, state, report_enabled=not args.no_report)
    finally:
        state.release_lock()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        sys.exit(EXIT_FAIL)
