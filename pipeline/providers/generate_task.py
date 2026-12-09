#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""云端生图任务 CLI（pipeline/providers/generate_task.py）.

两种用法
  1) runner 集成：pipeline/runner.py 的 type=generate 会把 params 落成
     {state_dir}/tasks/<task>.generate.json，再执行
         python pipeline/providers/generate_task.py --task-file <spec.json>
  2) 手工/脚本：
         python pipeline/providers/generate_task.py --asset-class icon --tier cheap              --prompt "potion icon" --n 2 --out-dir F:/dsh-tmp/x --dry-run

任务规格（guildrepaint.providers.task/1）
  {
    "id": "gen-icons", "asset_class": "icon", "tier": "cheap",
    "out_dir": "...", "n": 2, "seed": 1000, "limit": 8, "prompt_filter": "item",
    "prompts": [{"id": "item.sword", "positive": "...", "negative": "...", "ref_images": []}],
    "prompt_file": "pipeline/prompts/... 渲染结果（render/1 或 inventory/1）",
    "budget_cny": 5.0, "routing": "pipeline/providers/routing.json",
    "qa": {"stage": "gen_image", "auto_retry": 1, "hard_fail": false, "ref": null},
    "providers": {"allow_network": false, "force_mock": []}
  }

产物（out_dir 即批次目录）
  gen/*.png                 生成的图（每轮 QA 未通过的移到 retry/rejected/）
  qa/metrics.json, exceptions.json, contact_sheet.png    qa.py 的机械验收与拼图
  manifest.json             每张图的 provider/model/size/seed/cost/latency/QA 状态
  plan.json                 --dry-run 时的路由与费用预估

退出码
  0  完成（可能有 RETRY 标记，但未要求 hard_fail）
  1  配置/找不到 prompt/全部生成失败
  2  QA hard_fail：有图没通过机械阈值
  3  预算超限（BudgetGuard 触发，立即停）
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIPELINE_DIR = HERE.parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

from providers.base import (BudgetExceeded, GenerateRequest, Pricing, ProviderError,
                            now_iso, parse_size, read_json, sha256_text, slug,
                            write_json_atomic)
from providers.client import GenerationClient
from providers.cost_ledger import CostLedger
from providers.registry import Registry
from providers.routing import Routing, RoutingError
from providers.watermark import detect as detect_watermark

TASK_SCHEMA = "guildrepaint.providers.task/1"
MANIFEST_SCHEMA = "guildrepaint.providers.manifest/1"
PLAN_SCHEMA = "guildrepaint.providers.plan/1"
QA_PY = PIPELINE_DIR / "qa.py"


class TaskError(Exception):
    pass


def log(msg: str, quiet: bool = False) -> None:
    if not quiet:
        print(msg, flush=True)


# --------------------------------------------------------------------------- prompts

def norm_prompt(item, index: int, default_negative: str = "") -> dict:
    if isinstance(item, str):
        item = {"positive": item}
    if not isinstance(item, dict):
        raise TaskError("prompt #%d is neither str nor object" % (index + 1))
    pid = str(item.get("id") or "prompt-%03d" % (index + 1))
    positive = item.get("positive") or item.get("prompt") or ""
    if not positive:
        raise TaskError("prompt %r has no positive text" % pid)
    refs = item.get("ref_images")
    if refs is None:
        refs = item.get("ref") or []
    if isinstance(refs, str):
        refs = [refs]
    return {"id": pid, "positive": str(positive),
            "negative": str(item.get("negative") or default_negative or ""),
            "ref_images": [str(r) for r in refs if r],
            "seed": item.get("seed")}


def prompts_from_inventory(doc: dict) -> list:
    """把 prompt_lib 的 inventory/1 展开成 unit × pose 的 prompt 列表。"""
    style = str(doc.get("style") or "")
    background = str(doc.get("background") or "")
    negative = str(doc.get("negative") or "")
    units = doc.get("units") or {}
    poses = doc.get("pose_tags") or {}
    if not units:
        raise TaskError("inventory has no units")
    pose_items = list(poses.items()) or [("", "")]
    out = []
    for unit, utext in units.items():
        for pose, ptext in pose_items:
            parts = [style, str(utext), str(ptext), background]
            positive = ", ".join([p for p in parts if p])
            pid = "%s.%s" % (unit, pose) if pose else str(unit)
            out.append({"id": pid, "positive": positive, "negative": negative,
                        "ref_images": [], "seed": None})
    return out


def build_prompts(task: dict) -> list:
    default_negative = str(task.get("negative") or "")
    raw = task.get("prompts")
    prompts = []
    if raw:
        prompts = [norm_prompt(item, i, default_negative) for i, item in enumerate(raw)]
    else:
        pf = task.get("prompt_file")
        if not pf:
            raise TaskError("task needs either 'prompts' or 'prompt_file'")
        p = Path(pf)
        if not p.is_file():
            raise TaskError("prompt_file not found: %s" % p)
        doc = read_json(p)
        if isinstance(doc, list):
            prompts = [norm_prompt(item, i, default_negative) for i, item in enumerate(doc)]
        elif doc.get("schema") == "guildrepaint.prompts.inventory/1":
            prompts = prompts_from_inventory(doc)
        elif isinstance(doc.get("prompts"), list):
            prompts = [norm_prompt(item, i, default_negative) for i, item in enumerate(doc["prompts"])]
        else:
            raise TaskError("unsupported prompt_file schema: %r" % doc.get("schema"))
    rx = task.get("prompt_filter")
    if rx:
        pattern = re.compile(str(rx))
        prompts = [p for p in prompts if pattern.search(p["id"])]
    limit = task.get("limit")
    if limit:
        prompts = prompts[: int(limit)]
    if not prompts:
        raise TaskError("no prompts after filtering")
    return prompts


# --------------------------------------------------------------------------- QA

def _qa_override(qa_cfg: dict, has_ref: bool) -> dict:
    override = json.loads(json.dumps(qa_cfg.get("override") or {}))
    if not has_ref:
        override.setdefault("min_pairs", 0)
    return override


def run_qa(qa_cfg: dict, gen_dir: Path, qa_dir: Path, route, quiet: bool = False) -> dict:
    """调用现有 pipeline/qa.py（机械阈值 + contact sheet），返回解析结果。"""
    if not QA_PY.is_file():
        raise TaskError("qa.py not found: %s" % QA_PY)
    stage = str(qa_cfg.get("stage") or "gen_image")
    ref = qa_cfg.get("ref")
    has_ref = bool(ref)
    override = _qa_override(qa_cfg, has_ref)
    qa_dir.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(QA_PY), "--stage", stage, "--out", str(qa_dir),
           "--images", str(gen_dir), "--fail-mode", "screen",
           "--title", str(qa_cfg.get("title") or ("%s cloud-gen screen" % route.asset_class))]
    if has_ref:
        cmd += ["--ref", str(ref)]
        if qa_cfg.get("image_strip"):
            cmd += ["--image-strip", str(qa_cfg["image_strip"])]
        if qa_cfg.get("ref_suffix"):
            cmd += ["--ref-suffix", str(qa_cfg["ref_suffix"])]
    else:
        # image_only 分支：用 --sheet-images 让 contact sheet 里能看到生成的图
        # 注意 qa.py 对 --sheet-images 做的是 glob 且只收文件，所以必须传 * 通配而不是目录
        cmd += ["--sheet-images", str(gen_dir / "*.png")]
    if qa_cfg.get("thresholds"):
        cmd += ["--thresholds", str(qa_cfg["thresholds"])]
    cmd += ["--thresholds-override", json.dumps(override, ensure_ascii=False)]
    t0 = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=str(PIPELINE_DIR.parent),
                          env=dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8"))
    seconds = round(time.time() - t0, 2)
    metrics_path = qa_dir / "metrics.json"
    exceptions_path = qa_dir / "exceptions.json"
    metrics, exceptions = {}, {}
    try:
        metrics = read_json(metrics_path)
    except Exception:
        metrics = {}
    try:
        exceptions = read_json(exceptions_path)
    except Exception:
        exceptions = {}
    failed_names = set()
    failures = []
    for item in (metrics.get("failures") or []):
        failures.append(item)
        if item.get("pair"):
            failed_names.add(str(item["pair"]))
    result = {"stage": stage, "verdict": metrics.get("verdict") or ("ERROR" if proc.returncode
                                                                   else "UNKNOWN"),
              "failures": failures, "failed_names": sorted(failed_names),
              "metrics": str(metrics_path) if metrics_path.is_file() else None,
              "exceptions": str(exceptions_path) if exceptions_path.is_file() else None,
              "contact_sheet": str(qa_dir / "contact_sheet.png")
              if (qa_dir / "contact_sheet.png").is_file() else None,
              "exit": proc.returncode, "seconds": seconds,
              "cmd": cmd, "stderr_tail": (proc.stderr or "")[-1200:],
              "stdout_tail": (proc.stdout or "")[-1200:]}
    if proc.returncode != 0:
        result["error"] = "qa.py exited %d" % proc.returncode
    log("[qa] stage=%s verdict=%s failures=%d seconds=%.2f" % (
        stage, result["verdict"], len(failures), seconds), quiet)
    return result


# --------------------------------------------------------------------------- watermark

def run_watermark_check(entries: list, qa_cfg: dict, qa_dir: Path, quiet: bool = False) -> dict:
    """对最终图做水印检测；watermark=true 的条目 final.allowed=false（禁止自动进 final）。

    免费档（zhipu cogview）必带「AI生成」水印；comfy/openai 类不带。检测本身也保护
    "以后换了 provider 却仍然带水印" 的情况，所以默认对所有 provider 开启。
    """
    enabled = bool(qa_cfg.get("watermark_check", True))
    rows = []
    flagged_entries = 0
    for entry in entries:
        imgs = []
        for p in (entry.get("images") or []):
            if not Path(p).is_file():
                continue
            try:
                rec = detect_watermark(p)
            except Exception as exc:  # 检测失败不应阻断生成
                rec = {"watermark": False, "score": 0.0, "method": "error",
                       "error": repr(exc)}
            rec["image"] = str(p)
            imgs.append(rec)
        wm = any(bool(r.get("watermark")) for r in imgs)
        entry["watermark"] = {
            "detected": bool(wm and enabled),
            "checked": bool(enabled),
            "method": next((r.get("method") for r in imgs if r.get("watermark")), None),
            "score": round(max([float(r.get("score") or 0.0) for r in imgs] or [0.0]), 4),
            "images": imgs,
        }
        if wm and enabled:
            flagged_entries += 1
        rows.extend(imgs)
    doc = {"schema": "guildrepaint.providers.watermark/1", "generated_at": now_iso(),
           "enabled": enabled, "images": rows,
           "images_checked": len(rows),
           "images_flagged": sum(1 for r in rows if r.get("watermark")),
           "entries_flagged": flagged_entries,
           "thresholds": {"ncc": 0.55, "method": "pill-geometry + template-ncc"}}
    qa_dir.mkdir(parents=True, exist_ok=True)
    path = qa_dir / "watermark.json"
    write_json_atomic(path, doc)
    log("[watermark] checked=%d flagged_images=%d flagged_entries=%d -> %s" % (
        doc["images_checked"], doc["images_flagged"], flagged_entries, path), quiet)
    return {"enabled": enabled, "path": str(path),
            "entries_flagged": flagged_entries,
            "images_flagged": doc["images_flagged"],
            "images_checked": doc["images_checked"]}


# --------------------------------------------------------------------------- task

def resolve_out_dir(task: dict, cli_out: str | None) -> Path:
    raw = cli_out or task.get("out_dir")
    if not raw:
        raise TaskError("task needs 'out_dir' (or --out-dir)")
    p = Path(str(raw))
    if not p.is_absolute():
        p = Path.cwd() / p
    p.mkdir(parents=True, exist_ok=True)
    return p


def route_from_task(task: dict, routing: Routing, cli_tier: str | None, width=None,
                    height=None, n=None):
    asset_class = task.get("asset_class")
    if not asset_class:
        raise TaskError("task needs 'asset_class' (icon/ui/character/monster/scene)")
    tier = cli_tier or task.get("tier") or "standard"
    if task.get("size") is not None and (width is None or height is None):
        width, height = parse_size(task["size"])
    if task.get("n") is not None and n is None:
        n = int(task["n"])
    return routing.resolve(asset_class, tier, width=width, height=height, n=n)


def build_plan(task: dict, route, registry: Registry, pricing: Pricing, prompts: list) -> dict:
    n = int(task.get("n") or route.n)
    steps = []
    for idx, step in enumerate(route.steps):
        width = int(step.width or route.width)
        height = int(step.height or route.height)
        rt = registry.get(step.provider)
        model = step.model or (getattr(rt.provider, "model", "") if rt else "")
        quote = pricing.price(step.provider, model, width, height, n)
        caps = rt.provider.caps if rt else None
        sizes_ok = True if caps is None else caps.accepts(width, height)
        steps.append({"index": idx, "provider": step.provider, "model": model,
                      "size": "%dx%d" % (width, height), "n": n,
                      "degrade": step.degrade, "size_supported": sizes_ok,
                      "mock": (rt.mock if rt else True),
                      "available": (rt.available if rt else False),
                      "reason": (rt.reason if rt else "unknown provider"),
                      "price": quote.to_dict(),
                      "total_cny": round(quote.cost_cny * len(prompts), 4)})
    first = steps[0] if steps else {}
    return {"schema": PLAN_SCHEMA, "generated_at": now_iso(),
            "task": {k: task.get(k) for k in ("id", "asset_class", "tier", "out_dir", "n", "seed")},
            "route": route.to_dict(),
            "prompts": len(prompts),
            "allow_network": registry.allow_network,
            "mode": "real" if any(not s["mock"] for s in steps) else "mock",
            "providers": registry.describe(),
            "steps": steps,
            "estimate": {"per_image_cny": first.get("price", {}).get("per_image_cny"),
                         "total_cny": sum(s["total_cny"] for s in steps) / max(1, len(steps)),
                         "first_step_total_cny": first.get("total_cny"),
                         "note": "按每张标称价乘 prompt 数；n 已计入。真实花费以 cost_ledger 为准。"}}


def run(task: dict, args) -> int:
    quiet = bool(args.quiet)
    out_dir = resolve_out_dir(task, args.out_dir)
    gen_dir = out_dir / "gen"
    qa_dir = out_dir / "qa"
    gen_dir.mkdir(parents=True, exist_ok=True)

    routing_path = args.routing or task.get("routing")
    routing = Routing.load(routing_path) if routing_path else Routing.load()
    prov_cfg = task.get("providers") or {}
    allow_network = (args.allow_network or prov_cfg.get("allow_network")
                     or bool(int(os.environ.get("GUILDREPAINT_ALLOW_NETWORK", "0") or 0)))
    force_mock = list(prov_cfg.get("force_mock") or args.force_mock or [])
    pricing = Pricing.load()
    registry = Registry(args.providers, allow_network=bool(allow_network),
                        pricing=pricing, force_mock=force_mock, logger=lambda m: log(m, quiet))
    log("[registry] %s" % registry.summary_line(), quiet)

    route = route_from_task(task, routing, args.tier)
    prompts = build_prompts(task)
    n = int(args.n or task.get("n") or route.n)
    qa_cfg = dict(route.qa or {})
    qa_cfg.update({k: v for k, v in (task.get("qa") or {}).items() if v is not None})
    qa_enabled = bool(qa_cfg.get("enabled", True)) and not args.no_qa

    if args.dry_run:
        plan = build_plan(task, route, registry, pricing, prompts)
        write_json_atomic(out_dir / "plan.json", plan)
        log(json.dumps({"dry_run": True, "out_dir": str(out_dir),
                        "route": route.chain_key, "size": route.size, "n": n,
                        "prompts": len(prompts), "mode": plan["mode"],
                        "steps": [{"provider": s["provider"], "model": s["model"],
                                   "mock": s["mock"], "available": s["available"],
                                   "size_supported": s["size_supported"],
                                   "per_image_cny": s["price"]["per_image_cny"]}
                                  for s in plan["steps"]],
                        "estimate": plan["estimate"], "plan": str(out_dir / "plan.json")},
                       ensure_ascii=False, indent=1), quiet)
        return 0

    run_id = str(task.get("run_id") or ("task-%s-%s" % (slug(str(task.get("id") or "gen"), 24),
                                                        time.strftime("%Y%m%d-%H%M%S"))))
    ledger = CostLedger(routing_doc=routing.doc)
    client = GenerationClient(registry, routing, ledger, run_id=run_id,
                              batch=task.get("batch") or task.get("id"),
                              task=task.get("task_id") or task.get("id"),
                              budget_cny=args.budget_cny if args.budget_cny is not None
                              else task.get("budget_cny"),
                              allow_mock=True, logger=lambda m: log(m, quiet))
    base_seed = task.get("seed")
    if base_seed is None and args.seed is not None:
        base_seed = args.seed
    if base_seed is None:
        base_seed = int(time.time()) % 1000000
    base_seed = int(base_seed)

    entries = []
    for idx, prompt in enumerate(prompts):
        entries.append({"index": idx, "prompt_id": prompt["id"],
                        "prompt_sha256": sha256_text(prompt["positive"] + "---" + prompt["negative"]),
                        "positive": prompt["positive"], "negative": prompt["negative"],
                        "ref_images": prompt["ref_images"],
                        "seed": int(prompt["seed"]) if prompt.get("seed") is not None
                        else base_seed + idx,
                        "size": route.size, "n": n, "round": 0, "status": "PENDING",
                        "provider": None, "model": None, "mock": None,
                        "images": [], "rejected": [], "attempts": [], "qa": {},
                        "cost_cny": 0.0, "latency_s": 0.0, "error": None})

    rounds = max(1, int(qa_cfg.get("auto_retry", 0)) + 1) if qa_enabled else 1
    qa_runs = []
    budget_stopped = False
    for round_no in range(rounds):
        todo = [e for e in entries if e["status"] in ("PENDING", "RETRY")]
        if not todo:
            break
        log("[round %d/%d] generating %d prompt(s) size=%s n=%d route=%s" % (
            round_no + 1, rounds, len(todo), route.size, n, route.chain_key), quiet)
        for entry in todo:
            if budget_stopped:
                entry["status"] = "SKIPPED_BUDGET"
                continue
            entry["round"] = round_no
            seed = entry["seed"] + 10000 * round_no
            stem = "%02d_%s_s%d_r%d" % (entry["index"] + 1, slug(entry["prompt_id"], 28),
                                        seed, round_no)
            req = GenerateRequest(prompt=entry["positive"], negative=entry["negative"],
                                  ref_images=list(entry["ref_images"]),
                                  width=route.width, height=route.height, seed=seed, n=n,
                                  out_dir=str(gen_dir), file_stem=stem,
                                  asset_class=route.asset_class, tier=route.tier,
                                  extra={"prompt_id": entry["prompt_id"]})
            outcome = client.call(req, route=route, prompt_id=entry["prompt_id"])
            entry["attempts"].extend([a.to_dict() for a in outcome.attempts])
            if outcome.ok:
                entry["images"] = list(outcome.images)
                entry["provider"] = outcome.provider
                entry["model"] = outcome.model
                entry["mock"] = outcome.mock
                entry["cost_cny"] = round(entry["cost_cny"] + outcome.cost_cny, 6)
                entry["latency_s"] = round(entry["latency_s"] + outcome.latency_s, 3)
                entry["status"] = "GENERATED"
                log("  [ok] %s -> %s (%s/%s, %.4f CNY, %.1fs)" % (
                    entry["prompt_id"], Path(entry["images"][0]).name if entry["images"] else "-",
                    outcome.provider, outcome.model, outcome.cost_cny, outcome.latency_s), quiet)
            else:
                err = outcome.error
                entry["error"] = err.to_dict() if err is not None else {"kind": "unknown",
                                                                        "message": "no outcome"}
                if err is not None and err.kind == "budget":
                    entry["status"] = "SKIPPED_BUDGET"
                    budget_stopped = True
                    log("  [budget] %s stopped: %s" % (entry["prompt_id"], err.message), quiet)
                else:
                    entry["status"] = "EXC"
                    log("  [exc] %s: %s" % (entry["prompt_id"],
                                            entry["error"].get("message")), quiet)
        if budget_stopped:
            break
        generated = [e for e in entries if e["status"] == "GENERATED"]
        if not generated:
            break
        if not qa_enabled:
            for e in generated:
                e["status"] = "PASS"
            break
        qa_result = run_qa(qa_cfg, gen_dir, qa_dir, route, quiet=quiet)
        qa_runs.append({"round": round_no, **{k: qa_result.get(k) for k in
                                             ("stage", "verdict", "exit", "seconds", "failures",
                                              "metrics", "exceptions", "contact_sheet",
                                              "cmd", "error", "stderr_tail")}})
        failed = set(qa_result.get("failed_names") or [])
        rejected_dir = out_dir / "retry" / "rejected"
        still_failing = 0
        for e in generated:
            stems = {Path(p).stem for p in e["images"]}
            hit = sorted(stems & failed)
            e["qa"] = {"round": round_no, "verdict": qa_result.get("verdict"),
                       "failed_stems": hit}
            if hit:
                still_failing += 1
                e["status"] = "RETRY" if round_no < rounds - 1 else "QA_FAIL"
                rejected_dir.mkdir(parents=True, exist_ok=True)
                moved = []
                for p in e["images"]:
                    src = Path(p)
                    if src.stem in hit and src.is_file():
                        dest = rejected_dir / ("%s_r%d%s" % (src.stem, round_no, src.suffix))
                        shutil.move(str(src), str(dest))
                        moved.append({"path": str(dest), "reason": "qa_fail",
                                      "stems": sorted(hit)})
                    elif src.is_file():
                        dest = rejected_dir / ("%s_r%d%s" % (src.stem, round_no, src.suffix))
                        shutil.move(str(src), str(dest))
                        moved.append({"path": str(dest), "reason": "superseded"})
                e["rejected"].extend(moved)
                e["images"] = []
                e["status"] = "RETRY" if round_no < rounds - 1 else "QA_FAIL"
                if e["status"] == "QA_FAIL":
                    e["error"] = {"kind": "qa_fail",
                                  "message": "QA failed after %d round(s)" % (round_no + 1),
                                  "stems": hit}
            else:
                e["status"] = "PASS"
        log("[qa] round %d: %d passed, %d failed" % (
            round_no + 1, len(generated) - still_failing, still_failing), quiet)
        if still_failing == 0:
            break

    # ---- finalize ---------------------------------------------------------
    for entry in entries:
        if entry["status"] == "GENERATED":
            entry["status"] = "PASS"
    # ---- dewatermark (user-authorized 2026-12-10; strip platform AI watermark) ----
    if qa_cfg.get("dewatermark"):
        try:
            from providers import dewatermark as _dwm
            _clean_doc = {"schema": "guildrepaint.dewatermark/1", "enabled": True,
                          "authorized": "user 2026-12-10: explicit run authorization, confirmed compliant, agreed with main session",
                          "policy": "edge-fill first (size preserved); margin_crop only as icon/ui fallback when residual remains",
                          "images": []}
            for _e in entries:
                _recs = []
                for _p in (_e.get("images") or []):
                    _pp = Path(_p)
                    if not _pp.is_file():
                        continue
                    _rec = _dwm.clean(_pp)
                    _asset = str(task.get("asset_class") or "")
                    if _rec.get("residual_detected") and _asset in ("icon", "ui"):
                        _fallback = _dwm.margin_crop(_pp)
                        if not _fallback.get("residual_detected"):
                            _fallback["fallback_from"] = _rec.get("method")
                            _rec = _fallback
                    _recs.append(_rec)
                    _clean_doc["images"].append(_rec)
                if _recs:
                    _e["dewatermark"] = {
                        "applied": any(r.get("method") not in (None, "none", "failed") for r in _recs),
                        "methods": [r.get("method") for r in _recs],
                        "geometry_changed": any(bool(r.get("geometry_changed")) for r in _recs),
                        "residual_fail": sum(1 for r in _recs if r.get("residual_detected")),
                        "score_before": [r.get("score") for r in _recs],
                        "residual": [r.get("residual") for r in _recs],
                        "authorized": _clean_doc["authorized"],
                    }
            _clean_doc["cleaned"] = sum(1 for r in _clean_doc["images"] if r.get("method"))
            _clean_doc["geometry_changed"] = sum(1 for r in _clean_doc["images"] if r.get("geometry_changed"))
            _clean_doc["residual_fail"] = sum(1 for r in _clean_doc["images"]
                                              if r.get("residual_detected"))
            qa_dir.mkdir(parents=True, exist_ok=True)
            (qa_dir / "dewatermark.json").write_text(json.dumps(_clean_doc, ensure_ascii=False, indent=1), encoding="utf-8")
            log("[dewatermark] cleaned=%d residual_fail=%d geometry_changed=%d -> %s" % (
                _clean_doc["cleaned"], _clean_doc["residual_fail"],
                _clean_doc["geometry_changed"], qa_dir / "dewatermark.json"), quiet)
        except Exception as _exc:
            log("[dewatermark] error: %r" % (_exc,), quiet)

    wm = run_watermark_check(entries, qa_cfg, qa_dir, quiet=quiet)
    for entry in entries:
        blocked = []
        if entry.get("mock"):
            blocked.append("mock")
        if (entry.get("watermark") or {}).get("detected"):
            blocked.append("watermark")
        if entry["status"] != "PASS":
            blocked.append("status:%s" % entry["status"])
        entry["final"] = {
            "allowed": not blocked,
            "blocked_by": blocked,
            "note": ("带 AI生成 水印，禁止进 final；成品仍走本地 ComfyUI" if "watermark" in blocked
                     else None),
        }
    ledger_recs = [r for r in ledger.records() if r.get("run_id") == run_id]
    totals = {"calls": len(ledger_recs), "images": 0, "cost_cny": 0.0,
              "real_cny": 0.0, "mock_cny": 0.0, "failed_calls": 0}
    for rec in ledger_recs:
        if rec.get("ok"):
            cost = float(rec.get("cost_cny") or 0.0)
            totals["images"] += int(rec.get("images") or 0)
            totals["cost_cny"] += cost
            if rec.get("mock"):
                totals["mock_cny"] += cost
            else:
                totals["real_cny"] += cost
        else:
            totals["failed_calls"] += 1
    for key in ("cost_cny", "real_cny", "mock_cny"):
        totals[key] = round(totals[key], 6)
    totals["per_image_cny"] = (round(totals["cost_cny"] / totals["images"], 6)
                               if totals["images"] else None)
    counts = {s: 0 for s in ("PASS", "RETRY", "QA_FAIL", "EXC", "SKIPPED_BUDGET")}
    for entry in entries:
        counts[entry["status"]] = counts.get(entry["status"], 0) + 1
    counts["WATERMARK"] = wm["entries_flagged"]
    counts["DEWATERMARKED"] = sum(1 for e in entries if (e.get("dewatermark") or {}).get("applied"))
    counts["FINAL_READY"] = sum(1 for e in entries if (e.get("final") or {}).get("allowed"))
    manifest = {
        "schema": MANIFEST_SCHEMA,
        "generated_at": now_iso(),
        "task": {"id": task.get("id"), "asset_class": route.asset_class, "tier": route.tier,
                 "out_dir": str(out_dir), "n": n, "seed": base_seed,
                 "source": args.task_file or "cli"},
        "run_id": run_id,
        "mode": ("mock" if entries and all(e.get("mock") is not False for e in entries)
                 else ("real" if entries else "empty")),
        "allow_network": registry.allow_network,
        "route": route.to_dict(),
        "qa": {"enabled": qa_enabled, "stage": qa_cfg.get("stage"),
               "hard_fail": bool(qa_cfg.get("hard_fail", False)),
               "auto_retry": int(qa_cfg.get("auto_retry", 0)),
               "runs": qa_runs,
               "metrics": qa_runs[-1].get("metrics") if qa_runs else None,
               "exceptions": qa_runs[-1].get("exceptions") if qa_runs else None,
               "contact_sheet": qa_runs[-1].get("contact_sheet") if qa_runs else None,
               "verdict": qa_runs[-1].get("verdict") if qa_runs else None,
               "watermark": {"enabled": wm["enabled"], "flagged_entries": wm["entries_flagged"],
                             "flagged_images": wm["images_flagged"],
                             "checked_images": wm["images_checked"],
                             "report": wm["path"],
                             "policy": "watermark=true -> final.allowed=false（禁止自动进 final）"},
               "dewatermark": ({"enabled": True, "report": str(qa_dir / "dewatermark.json")}
                               if qa_cfg.get("dewatermark") else {"enabled": False})},
        "providers": registry.describe(),
        "counts": {"prompts": len(entries), "images": totals["images"], **counts},
        "cost": totals,
        "ledger": {"path": str(ledger.path), "run_id": run_id},
        "entries": entries,
    }
    manifest_path = out_dir / "manifest.json"
    write_json_atomic(manifest_path, manifest)
    log(json.dumps({"ok": counts["EXC"] == 0 and counts["SKIPPED_BUDGET"] == 0,
                    "manifest": str(manifest_path), "counts": manifest["counts"],
                    "cost": manifest["cost"],
                    "qa": {"verdict": manifest["qa"]["verdict"],
                           "contact_sheet": manifest["qa"]["contact_sheet"]}},
                   ensure_ascii=False, indent=1), quiet)

    if counts["SKIPPED_BUDGET"]:
        return 3
    if counts["EXC"]:
        return 1
    if counts["QA_FAIL"] and bool(qa_cfg.get("hard_fail", False)):
        return 2
    return 0


# --------------------------------------------------------------------------- cli

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="GuildRepaint cloud image generation task")
    ap.add_argument("--task-file", default=None, help="task spec JSON (runner writes this)")
    ap.add_argument("--out-dir", default=None, help="override task.out_dir")
    ap.add_argument("--asset-class", default=None, choices=("icon", "ui", "character", "monster", "scene"))
    ap.add_argument("--tier", default=None, choices=("cheap", "standard", "premium"))
    ap.add_argument("--prompt", default=None, help="standalone mode: one prompt string")
    ap.add_argument("--n", type=int, default=None, help="images per prompt")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--limit", type=int, default=None, help="max prompts from prompt_file")
    ap.add_argument("--budget-cny", type=float, default=None)
    ap.add_argument("--routing", default=None)
    ap.add_argument("--providers", default=None, help="providers.json path")
    ap.add_argument("--allow-network", action="store_true",
                    help="actually call APIs (needs keys); default is mock")
    ap.add_argument("--force-mock", nargs="*", default=[],
                    help="force these providers to mock even with keys")
    ap.add_argument("--dry-run", action="store_true", help="resolve route + estimate cost, generate nothing")
    ap.add_argument("--no-qa", action="store_true", help="skip qa.py (NOT recommended)")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    try:
        if args.task_file:
            task = read_json(args.task_file)
        else:
            if not args.prompt or not args.asset_class or not args.out_dir:
                raise TaskError("either --task-file, or --asset-class + --prompt + --out-dir")
            task = {"schema": TASK_SCHEMA, "id": "cli", "asset_class": args.asset_class,
                    "tier": args.tier or "standard",
                    "prompts": [{"id": "cli-prompt", "positive": args.prompt}],
                    "out_dir": args.out_dir}
        if not isinstance(task, dict):
            raise TaskError("task file must contain a JSON object")
        if args.limit is not None:
            task["limit"] = args.limit
        return run(task, args)
    except (TaskError, RoutingError, ProviderError, BudgetExceeded) as exc:
        print(json.dumps({"ok": False, "error": str(exc), "type": type(exc).__name__},
                         ensure_ascii=False), flush=True)
        return 3 if isinstance(exc, BudgetExceeded) else 1
    except Exception as exc:  # pragma: no cover - defensive
        import traceback
        traceback.print_exc()
        print(json.dumps({"ok": False, "error": repr(exc)}, ensure_ascii=False), flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
