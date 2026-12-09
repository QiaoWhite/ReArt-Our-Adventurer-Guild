#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""无 key 全 mock 自测（pipeline/providers/selftest.py）.

验收口径（对应任务书）
  1. 没有 key 时所有 provider 都走 mock，产出真 PNG，不发任何网络请求。
  2. cost_ledger.jsonl 里有 mock 记录（含标称成本、耗时、provider/model/size）。
  3. routing.json 可解析：每个 asset_class × tier 都有链、尺寸符合策略、价格可查。
  4. fallback 链真的会降级（第一级失败 -> 下一级成功）。
  5. 预算闸门真的会停（小预算立即 BudgetExceeded，且不产出图）。
  6. generate_task.py 端到端：mock 生成 + qa.py 机械阈值 + contact sheet + manifest。
  7. QA 未通过会标 RETRY/QA_FAIL，hard_fail 时退出码 2。
  8. pipeline/runner.py 的 type=generate 能 dry-run 并真实执行一次（mock）。

运行
  python pipeline/providers/selftest.py
  python pipeline/providers/selftest.py --keep   # 保留临时目录（默认也保留，便于看证据）

说明
  * 自测会把 mock 记录写进真实的 pipeline/providers/cost_ledger.jsonl（append-only），
    这是验收要的"台账里有 mock 记录"；每条都带 run_id=selftest-* 便于筛选。
  * 不调用任何外部 API；即使有 key 也会被 force_mock / allow_network=False 拦住。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIPELINE_DIR = HERE.parent
ROOT = PIPELINE_DIR.parents[1]
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

# 屏蔽外部 key / 联网开关，保证自测绝不发真实请求
for _key in ("ARK_API_KEY", "SILICONFLOW_API_KEY", "MODELSCOPE_API_KEY",
             "GUILDREPAINT_ALLOW_NETWORK"):
    os.environ.pop(_key, None)
os.environ["PYTHONUTF8"] = "1"

from providers.base import GenerateRequest, Pricing, ProviderError, read_json, write_json_atomic
from providers.client import GenerationClient
from providers.cost_ledger import BudgetGuard, CostLedger, summarize
from providers.registry import Registry
from providers.routing import Routing

QA_PY = PIPELINE_DIR / "qa.py"
RUNNER_PY = PIPELINE_DIR / "runner.py"
GEN_PY = HERE / "generate_task.py"
TS = datetime.now().strftime("%Y%m%d-%H%M%S")
ART = Path("F:/dsh-tmp/pipeline/providers-selftest") / TS
RESULTS = []


def log(msg=""):
    print(msg, flush=True)


def child_env() -> dict:
    env = dict(os.environ)
    for key in ("ARK_API_KEY", "SILICONFLOW_API_KEY", "MODELSCOPE_API_KEY",
                "GUILDREPAINT_ALLOW_NETWORK"):
        env.pop(key, None)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def check(name):
    def deco(fn):
        RESULTS.append((name, fn))
        return fn
    return deco


def _img_ok(path) -> dict:
    from PIL import Image
    p = Path(path)
    assert p.is_file(), "image missing: %s" % p
    with Image.open(p) as im:
        im.load()
        return {"path": str(p), "size": list(im.size), "mode": im.mode, "bytes": p.stat().st_size}


def _temp_providers(name: str, **enable) -> Path:
    """复制当前 providers.json 到临时文件，并按需打开某些 provider（selftest 专用）。"""
    from providers.registry import load_providers_config
    doc = load_providers_config()
    for prov, flags in enable.items():
        doc["providers"].setdefault(prov, {}).update(flags)
    p = ART / ("providers-%s.json" % name)
    write_json_atomic(p, doc)
    return p


def _make_watermarked_image(path, side: int = 1024) -> Path:
    """合成一张"右下角带 AI生成 胶囊水印"的图，用于验证检测器（几何阈值按真图标定）。"""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (side, side), (250, 246, 240))
    d = ImageDraw.Draw(im)
    d.ellipse([side * 0.25, side * 0.20, side * 0.75, side * 0.80],
              fill=(210, 70, 70), outline=(32, 32, 42), width=max(4, side // 80))
    w, h = int(side * 0.169), int(side * 0.069)
    margin = int(side * 0.0098)
    x1, y1 = side - 1 - margin, side - 1 - margin
    x0, y0 = x1 - w, y1 - h
    d.rounded_rectangle([x0, y0, x1, y1], radius=max(4, h // 2), fill=(168, 168, 168))
    font = None
    for cand in (r"C:/Windows/Fonts/msyh.ttc", r"C:/Windows/Fonts/arial.ttf"):
        try:
            font = ImageFont.truetype(cand, max(10, int(h * 0.62)))
            break
        except Exception:
            continue
    if font is None:
        font = ImageFont.load_default()
    text = "AI生成"
    bb = d.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    d.text((x0 + (w - tw) // 2 - bb[0], y0 + (h - th) // 2 - bb[1]), text,
           fill=(255, 255, 255), font=font)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return path


# --------------------------------------------------------------------------- tests

@check("configs: routing/providers/pricing 可解析")
def t_configs():
    routing = Routing.load()
    registry = Registry(allow_network=False, force_mock=())
    pricing = Pricing.load()
    problems = routing.validate(pricing=pricing,
                                caps_by_provider=registry.caps_by_provider())
    errors = [p for p in problems if p["level"] == "error"]
    warns = [p for p in problems if p["level"] == "warn"]
    assert not errors, "routing.validate errors: %s" % errors
    assert routing.class_names() == ["character", "icon", "monster", "scene", "ui"], routing.class_names()
    assert routing.tier_names() == ["cheap", "premium", "standard"], routing.tier_names()
    assert routing.budget_cny() is not None
    # 预算由 routing.json 决定（2026-12-10 曾为 0=取消付费；后被 8b1b83cb 调回 8 并启用 siliconflow）。
    # 自测只校验"预算存在且非负、mock 不占预算"，不锁定具体金额，避免和 lead 的策略调整打架。
    assert routing.budget_cny() >= 0.0, routing.budget_cny()
    assert routing.budget.get("include_mock") is False, routing.budget.get("include_mock")
    assert routing.per_call_max_cny() is None or routing.per_call_max_cny() > 0
    for name in ("ark", "siliconflow", "modelscope", "pollinations", "comfy-local", "zhipu"):
        assert registry.get(name) is not None, "provider %s missing from registry" % name
    for cls in ("icon", "ui"):
        chain = routing.resolve(cls, "cheap")
        providers = [s.provider for s in chain.steps]
        # 链内顺序随 lead 的配置变（zhipu 曾为首选，后被 siliconflow 前置）；这里只守不变量：
        # 免费 zhipu 草稿仍在链里（可作为降级/成本兜底），且链尾是 comfy-local。
        assert "zhipu" in providers, "%s:cheap should keep free zhipu draft in chain, got %s" % (cls, providers)
        assert chain.steps[-1].provider == "comfy-local", chain.steps[-1].provider
    return {"routes": len(routing.chain_keys()), "warnings": [w["msg"] for w in warns]}


@check("routing: 每个 asset_class x tier 的尺寸/顺序/价格")
def t_routes():
    routing = Routing.load()
    pricing = Pricing.load()
    expect_sizes = {
        ("icon", "cheap"): 512, ("icon", "standard"): 768, ("icon", "premium"): 1024,
        ("ui", "cheap"): 512, ("ui", "standard"): 1024, ("ui", "premium"): 1024,
        ("character", "cheap"): 768, ("character", "standard"): 1024,
        ("monster", "standard"): 1024,
        ("scene", "cheap"): 1024, ("scene", "standard"): 1536, ("scene", "premium"): 2048,
    }
    rows = []
    for cls in routing.class_names():
        for tier in routing.tier_names():
            route = routing.resolve(cls, tier)
            assert route.steps, "%s:%s has no steps" % (cls, tier)
            assert route.steps[-1].provider == "comfy-local", (
                "%s:%s must fall back to comfy-local, got %s" % (cls, tier, route.steps[-1].provider))
            if tier == "cheap" and cls in ("icon", "ui"):
                assert any(s.provider == "zhipu" for s in route.steps), (
                    "%s:cheap must keep free zhipu in chain, got %s" % (
                        cls, [s.provider for s in route.steps]))
            for step in route.steps:
                w = int(step.width or route.width)
                h = int(step.height or route.height)
                quote = pricing.price(step.provider, step.model or "", w, h, 1)
                assert quote.known, "unpriced step %s at %dx%d" % (step.label, w, h)
            want = expect_sizes.get((cls, tier))
            if want:
                assert route.width == want and route.height == want, (
                    "%s:%s size %s != expected %d" % (cls, tier, route.size, want))
            rows.append({"route": route.chain_key, "size": route.size, "n": route.n,
                         "chain": [s.label for s in route.steps]})
    return rows


@check("registry: 无 key 全部 mock，且 reason 可解释")
def t_registry_mock():
    registry = Registry(allow_network=False)
    rows = []
    for name in registry.names():
        rt = registry.get(name)
        assert rt.mock, "%s should be mock without keys/network" % name
        assert rt.reason, "%s mock without reason" % name
        if rt.disabled:
            # 被 providers.json 关掉的 provider 不允许用 mock 冒充可用（会产出假图）
            assert not rt.available, "%s disabled but still marked available" % name
        else:
            assert rt.available, "%s mock should be callable" % name
        rows.append({"provider": name, "reason": rt.reason, "disabled": bool(rt.disabled)})
    zhipu = registry.get("zhipu")
    assert zhipu is not None and not zhipu.disabled, "zhipu must be enabled"
    assert zhipu.mock and "ZHIPU_API_KEY" in (zhipu.reason or ""), zhipu.reason
    return rows


@check("mock: 生成真 PNG + ledger 记录标称成本")
def t_mock_generate():
    # 当前 providers.json 只开了免费档（zhipu/comfy-local）。这里临时打开 siliconflow，
    # 验证"标称成本"记账链路（仍 allow_network=False -> 只会 mock，不会真调用）。
    cfg = _temp_providers("mock-cost", siliconflow={"enabled": True})
    registry = Registry(cfg, allow_network=False)
    routing = Routing.load()
    ledger = CostLedger(ART / "ledger-mock.jsonl")
    # 当前 routing.budget_cny=0（用户取消云端付费），这里显式给一个预算上限，
    # 只为验证"标称成本"记账；真实扣费口径见 t_budget_stop（预算 0 会立即停）。
    client = GenerationClient(registry, routing, ledger, run_id="selftest-mock",
                              batch="selftest", task="mock-generate", allow_mock=True,
                              budget_cny=10.0, sleep=lambda s: None)
    from providers.routing import Route, RouteStep
    route = Route(asset_class="character", tier="cheap", chain_key="test:siliconflow-cost",
                  width=768, height=768, n=2,
                  steps=(RouteStep(provider="siliconflow", model="Kwai-Kolors/Kolors"),))
    assert route.steps[0].provider == "siliconflow", route.steps[0].label
    req = GenerateRequest(prompt="a red potion icon, flat colors", width=route.width,
                          height=route.height, seed=1234, n=2,
                          out_dir=str(ART / "mock" / "gen"), file_stem="potion",
                          asset_class="character", tier="cheap")
    outcome = client.call(req, route=route, prompt_id="icon.potion")
    assert outcome.ok, "mock generation failed: %s" % (outcome.error.to_dict() if outcome.error else "?")
    assert outcome.mock, "expected mock outcome"
    infos = [_img_ok(p) for p in outcome.images]
    assert len(infos) == 2, "wanted 2 images, got %d" % len(infos)
    assert infos[0]["size"] == [768, 768], infos[0]["size"]
    recs = [r for r in ledger.records() if r.get("run_id") == "selftest-mock"]
    ok_recs = [r for r in recs if r.get("ok")]
    assert ok_recs, "no success record in ledger"
    assert ok_recs[0]["mock"] is True and ok_recs[0]["billing"] == "mock"
    assert float(ok_recs[0]["cost_cny"]) > 0, "mock call should carry nominal cost"
    assert ok_recs[0]["model"] == route.steps[0].model, ok_recs[0]["model"]
    return {"images": infos, "cost_cny": outcome.cost_cny,
            "provider": outcome.provider, "model": outcome.model,
            "ledger": str(ledger.path), "records": len(recs)}


@check("fallback: 第一级 provider 失败会降到下一级")
def t_fallback():
    registry = Registry(allow_network=False)
    # 让 zhipu（icon:cheap 的首选）抛可重试的服务端错误（只改内存实例，不碰网络）
    rt = registry.get("zhipu")
    real_generate = rt.provider.generate

    def boom(req):
        raise ProviderError("server", "selftest injected failure", provider="zhipu",
                            model=rt.provider.model, retryable=True)

    rt.provider.generate = boom
    routing = Routing.load()
    from providers.routing import Route, RouteStep
    ledger = CostLedger(ART / "ledger-fallback.jsonl")
    client = GenerationClient(registry, routing, ledger, run_id="selftest-fallback",
                              batch="selftest", task="fallback", allow_mock=True,
                              budget_cny=10.0, sleep=lambda s: None)
    route = Route(asset_class="icon", tier="cheap", chain_key="test:zhipu-comfy",
                  width=512, height=512, n=1,
                  steps=(RouteStep(provider="zhipu", model="cogview-3-flash"),
                         RouteStep(provider="comfy-local",
                                   model="animagine-xl-4.0.safetensors",
                                   width=512, height=512)))
    assert route.steps[0].provider == "zhipu", route.steps[0].label
    req = GenerateRequest(prompt="fallback probe", width=route.width, height=route.height,
                          seed=7, n=1, out_dir=str(ART / "fallback" / "gen"),
                          file_stem="probe", asset_class="icon", tier="cheap")
    try:
        outcome = client.call(req, route=route, prompt_id="fallback")
    finally:
        rt.provider.generate = real_generate
    assert outcome.ok, "fallback chain did not recover: %s" % (
        outcome.error.to_dict() if outcome.error else "?")
    assert outcome.route_index == 1, "expected the comfy-local fallback, got index %d" % outcome.route_index
    assert outcome.provider == "comfy-local", outcome.provider
    first = outcome.attempts[0]
    assert first.ok is False and first.error_kind == "server", first.to_dict()
    recs = [r for r in ledger.records() if r.get("run_id") == "selftest-fallback"]
    assert any(not r.get("ok") for r in recs), "failure not recorded in ledger"
    assert any(r.get("ok") for r in recs), "success not recorded in ledger"
    return {"attempts": [a.to_dict() for a in outcome.attempts],
            "recovered_by": outcome.provider, "route_index": outcome.route_index,
            "failures_recorded": sum(1 for r in recs if not r.get("ok"))}


@check("budget: 预算超限立即停，不产出图")
def t_budget_stop():
    # 默认 providers.json 只开免费档（价格 0），预算闸门永远不会触发；临时打开 ark 用它的
    # 2K 标称价（0.52 CNY）来验证闸门（allow_network=False -> ark 仍是 mock，不真调用）。
    cfg = _temp_providers("budget", ark={"enabled": True})
    registry = Registry(cfg, allow_network=False)
    routing = Routing.load()
    ledger = CostLedger(ART / "ledger-budget.jsonl")
    guard = BudgetGuard(ledger, 0.0000001, include_mock=True, require_known_price=True)
    client = GenerationClient(registry, routing, ledger, run_id="selftest-budget",
                              budget_cny=0.0000001, include_mock_in_budget=True,
                              allow_mock=True, sleep=lambda s: None)
    from providers.routing import Route, RouteStep
    route = Route(asset_class="scene", tier="premium", chain_key="test:ark-budget",
                  width=2048, height=2048, n=1,
                  steps=(RouteStep(provider="ark", model="doubao-seedream-5-5"),))
    assert route.steps[0].provider == "ark", route.steps[0].label
    req = GenerateRequest(prompt="budget probe", width=route.width, height=route.height,
                          seed=1, n=1, out_dir=str(ART / "budget" / "gen"),
                          file_stem="probe", asset_class="scene", tier="premium")
    outcome = client.call(req, route=route, prompt_id="budget")
    assert not outcome.ok, "budget guard did not stop the call"
    assert outcome.error is not None and outcome.error.kind == "budget", outcome.error
    assert not outcome.images, "no image should be produced under budget stop"
    recs = [r for r in ledger.records() if r.get("run_id") == "selftest-budget"]
    assert recs and recs[-1]["error_kind"] == "budget", recs[-1] if recs else "no record"
    # 直接测 guard：估算已超预算 -> 抛 BudgetExceeded
    quote = Pricing.load().price("ark", "doubao-seedream-5-5", 2048, 2048, 1)
    try:
        guard.check(quote, context="selftest")
        raise AssertionError("guard.check should have raised")
    except ProviderError as exc:
        assert exc.kind == "budget", exc.kind
    return {"error": outcome.error.to_dict(), "quote": quote.to_dict()}


@check("task CLI: --dry-run 输出路由与费用预估")
def t_cli_dry_run():
    spec = {"schema": "guildrepaint.providers.task/1", "id": "selftest-dry",
            "asset_class": "character", "tier": "standard",
            "prompts": [{"id": "c1", "positive": "anime knight portrait"},
                        {"id": "c2", "positive": "anime mage portrait"}],
            "out_dir": str(ART / "dry-run"), "n": 2, "seed": 42}
    spec_path = ART / "task-dry.json"
    write_json_atomic(spec_path, spec)
    proc = subprocess.run([sys.executable, str(GEN_PY), "--task-file", str(spec_path),
                           "--dry-run"], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=child_env(), cwd=str(ROOT))
    assert proc.returncode == 0, "dry-run exit %d: %s" % (proc.returncode, proc.stderr[-800:])
    plan = read_json(ART / "dry-run" / "plan.json")
    assert plan["route"]["chain_key"] == "character:standard"
    assert plan["route"]["size"] == "1024x1024"
    assert plan["prompts"] == 2
    assert plan["steps"] and plan["steps"][0]["mock"] is True
    assert plan["estimate"]["per_image_cny"] is not None
    return {"plan": str(ART / "dry-run" / "plan.json"), "steps": plan["steps"],
            "estimate": plan["estimate"]}


def _write_task(path: Path, **over) -> Path:
    spec = {"schema": "guildrepaint.providers.task/1", "id": "selftest-gen",
            "asset_class": "icon", "tier": "cheap",
            "prompts": [{"id": "item.potion", "positive": "a red health potion icon, flat colors"},
                        {"id": "item.sword", "positive": "a steel sword icon, flat colors"}],
            "out_dir": str(ART / "generate"), "n": 1, "seed": 20261210,
            "qa": {"stage": "gen_image", "auto_retry": 0, "hard_fail": False}}
    spec.update(over)
    write_json_atomic(path, spec)
    return path


@check("task CLI: mock 生成 + qa.py + contact sheet + manifest")
def t_cli_generate():
    spec_path = _write_task(ART / "task-gen.json")
    proc = subprocess.run([sys.executable, str(GEN_PY), "--task-file", str(spec_path)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=child_env(), cwd=str(ROOT))
    assert proc.returncode == 0, "generate exit %d\nstdout=%s\nstderr=%s" % (
        proc.returncode, proc.stdout[-1500:], proc.stderr[-1500:])
    manifest = read_json(ART / "generate" / "manifest.json")
    assert manifest["schema"] == "guildrepaint.providers.manifest/1"
    assert manifest["mode"] == "mock"
    assert manifest["counts"]["prompts"] == 2
    assert manifest["counts"]["PASS"] == 2, manifest["counts"]
    assert manifest["cost"]["images"] == 2, manifest["cost"]
    assert manifest["qa"]["verdict"] in ("PASS", "WARN", "SCREEN"), manifest["qa"]["verdict"]
    # mock 图不应被误判为带水印；但 mock 不得自动进 final
    assert manifest["counts"]["WATERMARK"] == 0, manifest["counts"]
    wm_doc = manifest["qa"]["watermark"]
    assert wm_doc["enabled"] is True and Path(wm_doc["report"]).is_file(), wm_doc
    assert wm_doc["checked_images"] == 2, wm_doc
    sheet = manifest["qa"]["contact_sheet"]
    assert sheet and Path(sheet).is_file(), "contact sheet missing: %r" % sheet
    metrics = read_json(manifest["qa"]["metrics"])
    assert metrics["counts"]["pairs"] == 0 and metrics["counts"]["image_only"] == 2, metrics["counts"]
    for entry in manifest["entries"]:
        assert entry["status"] == "PASS", entry["status"]
        assert entry["mock"] is True
        assert entry["images"] and Path(entry["images"][0]).is_file()
        _img_ok(entry["images"][0])
        assert entry["watermark"]["detected"] is False, entry["watermark"]
        assert entry["final"]["allowed"] is False, entry["final"]
        assert "mock" in entry["final"]["blocked_by"], entry["final"]
    recs = [r for r in CostLedger().records() if r.get("run_id") == manifest["run_id"]]
    assert recs and all(r.get("mock") for r in recs), "ledger rows for run missing/not mock"
    return {"manifest": str(ART / "generate" / "manifest.json"), "counts": manifest["counts"],
            "cost": manifest["cost"], "verdict": manifest["qa"]["verdict"],
            "contact_sheet": sheet, "ledger_rows": len(recs)}


@check("task CLI: QA 不过 -> QA_FAIL/RETRY，hard_fail 退出码 2")
def t_cli_qa_fail():
    impossible = {"min_pairs": 0,
                  "image_metrics": {"readable64_lstd": {"min": 0.9999}}}
    spec_path = _write_task(ART / "task-qa-fail.json", id="selftest-qa-fail",
                            out_dir=str(ART / "qa-fail"), n=1,
                            qa={"stage": "gen_image", "auto_retry": 0, "hard_fail": True,
                                "override": impossible})
    proc = subprocess.run([sys.executable, str(GEN_PY), "--task-file", str(spec_path)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=child_env(), cwd=str(ROOT))
    assert proc.returncode == 2, "expected exit 2 (hard qa fail), got %d: %s" % (
        proc.returncode, proc.stdout[-800:])
    manifest = read_json(ART / "qa-fail" / "manifest.json")
    assert manifest["counts"]["QA_FAIL"] == 2, manifest["counts"]
    rejected = list((ART / "qa-fail" / "retry" / "rejected").glob("*.png"))
    assert len(rejected) == 2, "expected rejected images, got %d" % len(rejected)
    return {"exit": proc.returncode, "counts": manifest["counts"],
            "rejected": [str(p) for p in rejected]}


@check("runner 集成: type=generate dry-run + 真实 mock 执行")
def t_runner_integration():
    state = ART / "runner-state"
    batch = {
        "schema": "guildrepaint.pipeline.batch/1",
        "id": "selftest-cloud-gen",
        "title": "selftest: cloud generate task",
        "version": 1,
        "defaults": {"cwd": str(ROOT), "timeout_s": 600, "retries": 0},
        "tasks": [{
            "id": "gen",
            "type": "generate",
            "description": "provider pipeline smoke (mock)",
            "params": {"asset_class": "icon", "tier": "cheap",
                       "prompts": [{"id": "item.ring", "positive": "a gold ring icon"}],
                       "out_dir": "{state_dir}/gen",
                       "n": 1, "seed": 555,
                       "qa": {"stage": "gen_image", "auto_retry": 0, "hard_fail": False}},
            "outputs": ["{state_dir}/gen/manifest.json"],
            "timeout_s": 600
        }]
    }
    batch_path = ART / "batch-generate.json"
    write_json_atomic(batch_path, batch)
    dry = subprocess.run([sys.executable, str(RUNNER_PY), "--batch", str(batch_path),
                          "--state-dir", str(state), "--dry-run"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace",
                         env=child_env(), cwd=str(ROOT))
    assert dry.returncode == 0, "runner dry-run exit %d\n%s\n%s" % (
        dry.returncode, dry.stdout[-1500:], dry.stderr[-1000:])
    plan = read_json(state / "plan.json")
    task = plan["tasks"][0]
    assert task["type"] == "generate"
    assert task["would_status"] == "run", task["would_status"]
    assert "generate_task.py" in task.get("argv_text", ""), task.get("argv_text")
    assert not task.get("config_error"), task.get("config_error")
    # 真实执行一次（mock，无 GPU、无网络）
    real = subprocess.run([sys.executable, str(RUNNER_PY), "--batch", str(batch_path),
                           "--state-dir", str(state), "--no-report"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=child_env(), cwd=str(ROOT), timeout=600)
    assert real.returncode == 0, "runner run exit %d\n%s\n%s" % (
        real.returncode, real.stdout[-2000:], real.stderr[-1500:])
    status = read_json(state / "status.json")
    assert status["tasks"]["gen"]["status"] == "ok", status["tasks"]["gen"]
    manifest = read_json(state / "gen" / "manifest.json")
    assert manifest["counts"]["PASS"] == 1, manifest["counts"]
    return {"dry_run_exit": dry.returncode, "run_exit": real.returncode,
            "argv": task.get("argv_text"), "task_status": status["tasks"]["gen"]["status"],
            "manifest": str(state / "gen" / "manifest.json")}


@check("zhipu: 免费档草稿（价格 0 + 水印预期 + 不占预算）")
def t_zhipu_free_draft():
    registry = Registry(allow_network=False)
    routing = Routing.load()
    ledger = CostLedger(ART / "ledger-zhipu.jsonl")
    client = GenerationClient(registry, routing, ledger, run_id="selftest-zhipu",
                              batch="selftest", task="zhipu-draft", allow_mock=True,
                              sleep=lambda s: None)
    from providers.routing import Route, RouteStep
    route = Route(asset_class="icon", tier="cheap", chain_key="test:zhipu-draft",
                  width=512, height=512, n=1,
                  steps=(RouteStep(provider="zhipu", model="cogview-3-flash"),))
    assert route.steps[0].provider == "zhipu", route.steps[0].label
    assert route.steps[0].model == "cogview-3-flash", route.steps[0].model
    req = GenerateRequest(prompt="a small blue mana potion icon, flat colors", width=512,
                          height=512, seed=11, n=1, out_dir=str(ART / "zhipu" / "gen"),
                          file_stem="mana", asset_class="icon", tier="cheap")
    outcome = client.call(req, route=route, prompt_id="zhipu.draft")
    assert outcome.ok and outcome.mock and outcome.provider == "zhipu", outcome.to_dict()
    info = _img_ok(outcome.images[0])
    assert info["size"] == [512, 512], info["size"]
    recs = [r for r in ledger.records() if r.get("run_id") == "selftest-zhipu"]
    ok = [r for r in recs if r.get("ok")]
    assert ok, "no success record in ledger"
    assert float(ok[0]["cost_cny"]) == 0.0 and ok[0]["price_known"] is True, ok[0]
    assert ok[0]["model"] == "cogview-3-flash", ok[0]["model"]
    assert client.budget.spent() == 0.0, "free tier must not consume budget"
    # 适配器尺寸规划：512/768 -> 官方 1024 生成再本地缩放；1024 -> 原样
    from providers.zhipu import ZhipuProvider
    p = ZhipuProvider(api_key="dummy", model="cogview-3-flash")
    assert p.plan_size(512, 512) == (1024, 1024, 512, 512, True), p.plan_size(512, 512)
    assert p.plan_size(768, 768) == (1024, 1024, 768, 768, True), p.plan_size(768, 768)
    assert p.plan_size(1024, 1024) == (1024, 1024, 1024, 1024, False), p.plan_size(1024, 1024)
    assert p.plan_size(2048, 2048)[0] <= 1440, p.plan_size(2048, 2048)
    return {"provider": outcome.provider, "model": outcome.model, "cost_cny": outcome.cost_cny,
            "plan_512": list(p.plan_size(512, 512)), "plan_768": list(p.plan_size(768, 768)),
            "ledger_records": len(recs)}


@check("watermark: 右下角 AI生成 胶囊检测（正/负样本 + 缩放）")
def t_watermark_detect():
    from providers.watermark import detect as wm_detect
    from providers.mock import render_mock
    from PIL import Image, ImageDraw

    wm_dir = ART / "watermark"
    wm_path = _make_watermarked_image(wm_dir / "synthetic-watermarked.png", 1024)
    clean = Image.open(wm_path).convert("RGB")
    ImageDraw.Draw(clean).rectangle(
        [clean.width * 0.78, clean.height * 0.88, clean.width, clean.height],
        fill=(250, 246, 240))
    clean_path = wm_dir / "synthetic-clean.png"
    clean.save(clean_path)
    scaled_path = wm_dir / "synthetic-watermarked-512.png"
    Image.open(wm_path).convert("RGB").resize((512, 512), Image.LANCZOS).save(scaled_path)
    mock_path = render_mock(wm_dir / "mock.png", 512, 512, seed=5, label="mock")

    r_wm = wm_detect(wm_path)
    r_scaled = wm_detect(scaled_path)
    r_clean = wm_detect(clean_path)
    r_mock = wm_detect(mock_path)
    assert r_wm["watermark"] and r_wm["score"] >= 0.5, r_wm
    assert r_wm["bbox"], r_wm
    assert r_scaled["watermark"], r_scaled
    assert not r_clean["watermark"], r_clean
    assert not r_mock["watermark"], r_mock
    probe = Path(r"F:/dsh-tmp/cloud-tests/zhipu/probe/probe-1024-fixed.png")
    probe_row = None
    if probe.is_file():
        probe_row = wm_detect(probe)
        assert probe_row["watermark"], probe_row
    return {"synthetic": {"score": r_wm["score"], "method": r_wm["method"],
                          "bbox": r_wm["bbox"], "ratios": r_wm["ratios"]},
            "scaled_512": r_scaled["watermark"], "clean": r_clean["watermark"],
            "mock": r_mock["watermark"], "real_probe": probe_row}


@check("dewatermark: 去水印后干净、尺寸不变、平坦区不误报")
def t_dewatermark():
    from providers.watermark import detect as wm_detect
    from providers import dewatermark as dwm
    from PIL import Image

    work = ART / "dewatermark"
    wm_path = _make_watermarked_image(work / "wm.png", 640)
    size_before = Image.open(wm_path).size
    rec = dwm.clean(wm_path)
    size_after = Image.open(wm_path).size
    post = wm_detect(wm_path)
    assert rec.get("detected") is True and rec.get("method"), rec
    assert post["watermark"] is False, post
    assert size_before == size_after, (size_before, size_after)
    assert rec.get("geometry_changed") is False, rec
    # 平坦区域回归：填掉水印后的纯色区不得被模板 NCC 误报（实测曾出现 NCC=30）
    flat = work / "flat.png"
    Image.new("RGB", (512, 512), (250, 250, 250)).save(flat)
    assert wm_detect(flat)["watermark"] is False, wm_detect(flat)
    # margin_crop 兜底：干净图上裁剪+边缘补回，尺寸不变且仍干净
    crop_path = work / "margin.png"
    Image.open(wm_path).convert("RGB").save(crop_path)
    mc = dwm.margin_crop(crop_path)
    assert mc.get("method") and mc.get("residual_detected") is False, mc
    assert Image.open(crop_path).size == size_before, Image.open(crop_path).size
    return {"method": rec.get("method"), "score_before": rec.get("score"),
            "residual": rec.get("residual"), "size": list(size_before),
            "margin_crop": mc.get("method")}


@check("ledger: 仓库台账有 mock 记录，汇总脚本可算钱")
def t_ledger_summary():
    ledger = CostLedger()
    records = ledger.records()
    mock_recs = [r for r in records if r.get("mock")]
    assert records, "cost_ledger.jsonl is empty"
    assert mock_recs, "cost_ledger.jsonl has no mock records"
    doc = summarize(records, group_by=("provider", "model"))
    assert doc["totals"]["calls"] == len(records) - sum(1 for r in records if r.get("corrupt_line"))
    assert doc["totals"]["images"] >= len(mock_recs)
    before = len(records)
    proc = subprocess.run([sys.executable, str(HERE / "cost_ledger.py"), "summary",
                           "--by", "provider,model", "--json"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=child_env(), cwd=str(ROOT))
    assert proc.returncode == 0, proc.stderr[-800:]
    out = json.loads(proc.stdout)
    assert out["rows"], "summary returned no rows"
    assert out["totals"]["calls"] == before
    # 台账现在跨 agent 共享：可能已有真实付费成功记录。不变量是
    #   real 支出 == billing=real 的成功调用成本之和；real-free 必须 0 成本；mock 必须 billing=mock。
    paid = [r for r in records if r.get("ok") and r.get("billing") == "real"]
    real_spend = round(sum(float(r.get("cost_cny") or 0) for r in paid), 6)
    assert abs(ledger.spent_cny(include_mock=False) - real_spend) < 1e-9, (
        ledger.spent_cny(include_mock=False), real_spend)
    free = [r for r in records if r.get("billing") == "real-free"]
    assert all(float(r.get("cost_cny") or 0) == 0.0 for r in free), "free tier must cost 0"
    assert all(bool(r.get("mock")) == (r.get("billing") == "mock") for r in records), \
        "billing/mock mismatch in ledger"
    return {"ledger": str(ledger.path), "records": len(records), "mock_records": len(mock_recs),
            "mock_cost_cny": out["totals"]["mock_cost_cny"],
            "real_cost_cny": out["totals"]["real_cost_cny"],
            "real_spend_cny": real_spend, "real_free_calls": len(free),
            "per_image_cny": out["totals"]["cost_per_image"]}


# --------------------------------------------------------------------------- main

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="GuildRepaint providers selftest (all mock)")
    ap.add_argument("--keep", action="store_true", help="keep temp artifacts (default: keep)")
    args = ap.parse_args(argv)
    ART.mkdir(parents=True, exist_ok=True)
    started = time.time()
    log("=" * 100)
    log("GuildRepaint providers selftest - all mock, no network, no GPU")
    log("artifacts: %s" % ART)
    log("ledger   : %s" % CostLedger().path)
    log("=" * 100)
    report = []
    for name, fn in RESULTS:
        t0 = time.time()
        try:
            detail = fn()
            seconds = round(time.time() - t0, 2)
            report.append({"name": name, "ok": True, "seconds": seconds, "detail": detail})
            log("[PASS] %-44s %6.2fs" % (name, seconds))
        except Exception as exc:
            seconds = round(time.time() - t0, 2)
            tb = traceback.format_exc()
            report.append({"name": name, "ok": False, "seconds": seconds,
                           "error": "%s: %s" % (type(exc).__name__, exc), "traceback": tb})
            log("[FAIL] %-44s %6.2fs  %s: %s" % (name, seconds, type(exc).__name__, exc))
            for line in tb.strip().splitlines()[-6:]:
                log("       " + line)
    ok = sum(1 for r in report if r["ok"])
    total = len(report)
    doc = {"schema": "guildrepaint.providers.selftest/1",
           "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
           "artifacts": str(ART), "seconds": round(time.time() - started, 2),
           "passed": ok, "total": total, "ok": ok == total, "results": report}
    write_json_atomic(ART / "selftest-report.json", doc)
    log("-" * 100)
    log("%d/%d checks passed in %.2fs  (report: %s)" % (ok, total, doc["seconds"],
                                                        ART / "selftest-report.json"))
    if ok != total:
        log("FAILED checks: %s" % ", ".join(r["name"] for r in report if not r["ok"]))
        return 1
    log("ALL PASS - all providers were mock; no API call, no GPU job, no game launch.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
