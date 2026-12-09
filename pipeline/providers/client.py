#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""生成编排层（pipeline/providers/client.py）.

一次 call() 做完整件事：
  1. 用 routing 解析 asset_class × tier -> 有序 fallback 链（cloud -> cloud -> local）。
  2. 逐级尝试：先查 provider 可用性 / 尺寸能力 / 是否 mock，再按 max_n 拆分请求。
  3. 每次真实 HTTP 调用前过 BudgetGuard；每次调用（成功或失败）写 cost_ledger。
  4. 失败按 kind 处理：rate_limit/server/network/timeout 在【同一级】重试后仍失败 -> 下一级；
     auth/no_key/config 直接把该 provider 本轮标死 -> 下一级；budget 立即终止（不再往下烧钱）。
  5. 返回 CallOutcome（含 attempts 明细），由 generate_task 落 manifest 并做 QA。

不做的事：不裁剪/不后处理图像、不跑 QA、不下载重试以外的 IO —— 保持这一层可单测。
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime

from .base import BudgetExceeded, GenerateRequest, ProviderError, RetryPolicy, slug
from .cost_ledger import BudgetGuard, CostLedger
from .registry import Registry
from .routing import Route, Routing


@dataclass
class Attempt:
    route_index: int
    provider: str
    model: str
    ok: bool = False
    size: str = ""
    n: int = 0
    seed: int | None = None
    mock: bool = False
    degraded: bool = False
    mode: str = ""
    cost_cny: float = 0.0
    latency_s: float = 0.0
    images: list = field(default_factory=list)
    error_kind: str | None = None
    error: str | None = None
    note: str | None = None

    def to_dict(self) -> dict:
        return {"route_index": self.route_index, "provider": self.provider, "model": self.model,
                "ok": self.ok, "size": self.size, "n": self.n, "seed": self.seed,
                "mock": self.mock, "degraded": self.degraded, "mode": self.mode,
                "cost_cny": round(self.cost_cny, 6), "latency_s": round(self.latency_s, 3),
                "images": list(self.images), "error_kind": self.error_kind,
                "error": self.error, "note": self.note}


@dataclass
class CallOutcome:
    images: list = field(default_factory=list)
    provider: str = ""
    model: str = ""
    mock: bool = False
    cost_cny: float = 0.0
    latency_s: float = 0.0
    route: str = ""
    route_index: int = -1
    degraded: bool = False
    attempts: list = field(default_factory=list)
    error: ProviderError | None = None

    @property
    def ok(self) -> bool:
        return self.error is None and bool(self.images)

    def to_dict(self) -> dict:
        return {"ok": self.ok, "images": list(self.images), "provider": self.provider,
                "model": self.model, "mock": self.mock,
                "cost_cny": round(self.cost_cny, 6),
                "latency_s": round(self.latency_s, 3), "route": self.route,
                "route_index": self.route_index, "degraded": self.degraded,
                "error": self.error.to_dict() if self.error is not None else None,
                "attempts": [a.to_dict() for a in self.attempts]}


def _new_run_id(prefix: str = "run") -> str:
    return "%s-%s-%s" % (prefix, datetime.now().strftime("%Y%m%d-%H%M%S"), uuid.uuid4().hex[:6])


class GenerationClient:
    def __init__(self, registry: Registry, routing: Routing, ledger: CostLedger | None = None, *,
                 run_id: str | None = None, batch: str | None = None, task: str | None = None,
                 budget_cny: float | None = None, per_call_max_cny: float | None = None,
                 include_mock_in_budget: bool | None = None, allow_mock: bool = True,
                 logger=None, sleep=time.sleep):
        self.registry = registry
        self.routing = routing
        self.ledger = ledger or CostLedger(routing_doc=routing.doc)
        self.run_id = run_id or _new_run_id()
        self.batch = batch
        self.task = task
        budget = routing.budget_cny(budget_cny)
        per_call = (per_call_max_cny if per_call_max_cny is not None
                    else routing.per_call_max_cny())
        include_mock = (routing.include_mock_in_budget() if include_mock_in_budget is None
                        else bool(include_mock_in_budget))
        self.budget = BudgetGuard(self.ledger, budget, include_mock=include_mock,
                                  per_call_max_cny=per_call,
                                  require_known_price=routing.require_known_price(),
                                  batch=batch)
        self.retry = RetryPolicy(**routing.retry_policy_kwargs(), sleep=sleep)
        self.allow_mock = bool(allow_mock)
        self.logger = logger or (lambda *a, **k: None)

    # -- public -------------------------------------------------------------
    def resolve(self, asset_class: str, tier: str = "standard", *, width=None, height=None,
                n=None) -> Route:
        return self.routing.resolve(asset_class, tier, width=width, height=height, n=n)

    def call(self, req: GenerateRequest, *, route: Route | None = None,
             prompt_id: str = "") -> CallOutcome:
        route = route or self.resolve(req.asset_class, req.tier, width=req.width,
                                      height=req.height, n=req.n)
        attempts = []
        last_error = None
        wall_start = time.time()
        for idx, step in enumerate(route.steps):
            rt = self.registry.get(step.provider)
            if rt is None:
                attempts.append(Attempt(idx, step.provider, step.model or "", ok=False,
                                        error_kind="config",
                                        error="provider %r not in registry" % step.provider))
                last_error = ProviderError("config", "unknown provider %r" % step.provider)
                continue
            if getattr(rt, "disabled", False):
                msg = "%s disabled in providers.json" % step.provider
                attempts.append(Attempt(idx, step.provider, step.model or "", ok=False,
                                        error_kind="unavailable", error=msg))
                last_error = ProviderError("unavailable", msg)
                continue
            provider, is_mock = self.registry.effective(step.provider, step.model)
            if provider is None:
                continue
            if is_mock and not self.allow_mock:
                attempts.append(Attempt(idx, step.provider, provider.model, ok=False,
                                        error_kind="unavailable", error="mock disabled"))
                last_error = ProviderError("unavailable", "mock disabled")
                continue
            if not is_mock and not rt.available:
                attempts.append(Attempt(idx, step.provider, provider.model, ok=False,
                                        error_kind="unavailable",
                                        error="provider down: %s" % rt.reason))
                last_error = ProviderError("unavailable", "provider down: %s" % rt.reason)
                continue

            width = int(step.width or route.width)
            height = int(step.height or route.height)
            degraded = False
            if not provider.caps.accepts(width, height):
                if step.degrade:
                    width, height = provider.caps.clamp(width, height)
                    degraded = True
                else:
                    msg = "size %dx%d not supported (max_side=%d sizes=%s)" % (
                        width, height, provider.caps.max_side_px,
                        ",".join(provider.caps.sizes) or "-")
                    attempts.append(Attempt(idx, step.provider, provider.model, ok=False,
                                            size="%dx%d" % (width, height),
                                            error_kind="unsupported", error=msg))
                    last_error = ProviderError("unsupported", msg)
                    continue

            n_total = max(1, int(step.n or (req.n if req.n else route.n)))
            chunk = max(1, int(provider.caps.max_n))
            n_chunks = (n_total + chunk - 1) // chunk
            collected, cost_total, latency_total = [], 0.0, 0.0
            mode = ""
            fatal = None
            for k, start in enumerate(range(0, n_total, chunk)):
                cn = min(chunk, n_total - start)
                seed = (int(req.seed) + start) if req.seed is not None else None
                stem = req.file_stem if n_chunks == 1 else "%s-c%02d" % (req.file_stem, k)
                sub = req.with_changes(width=width, height=height, n=cn, seed=seed,
                                       file_stem=stem)
                quote = provider.pricing.price(step.provider, provider.model, width, height, cn)
                try:
                    self.budget.check(quote, context="%s %s n=%d" % (route.chain_key,
                                                                     provider.model, cn))
                except BudgetExceeded as exc:
                    self._record(req, route, idx, provider, is_mock, sub, quote,
                                 images=[], ok=False, error=exc, prompt_id=prompt_id)
                    attempts.append(Attempt(idx, step.provider, provider.model, ok=False,
                                            size=sub.size, n=cn, seed=seed, mock=is_mock,
                                            error_kind=exc.kind, error=exc.message))
                    fatal = exc
                    break
                used = {"retries": 0}

                def on_retry(attempt, err, used=used):
                    used["retries"] = attempt
                    self.logger("[retry] %s %s attempt %d/%d: %s" % (
                        step.provider, provider.model, attempt, self.retry.max_retries,
                        err.message[:160]))

                t0 = time.time()
                try:
                    result = self.retry.run(lambda: provider.generate(sub), on_retry=on_retry)
                except ProviderError as exc:
                    latency = time.time() - t0
                    self._record(req, route, idx, provider, is_mock, sub, quote,
                                 images=[], ok=False, error=exc, prompt_id=prompt_id,
                                 latency_s=latency, n=cn, retries=used["retries"])
                    attempts.append(Attempt(idx, step.provider, provider.model, ok=False,
                                            size=sub.size, n=cn, seed=seed, mock=is_mock,
                                            error_kind=exc.kind, error=exc.message,
                                            latency_s=latency, note=exc.detail))
                    fatal = exc
                    break
                collected.extend(result.images)
                cost_total += float(result.cost_cny or 0.0)
                latency_total += float(result.latency_s or 0.0)
                mode = result.mode
                self._record(req, route, idx, provider, is_mock, sub, quote,
                             images=result.images, ok=True, latency_s=result.latency_s,
                             cost_cny=result.cost_cny, prompt_id=prompt_id,
                             mode=result.mode, n=cn, retries=used["retries"],
                             meta=result.meta)

            if fatal is not None:
                if fatal.kind == "budget":
                    return CallOutcome(images=[], provider=step.provider,
                                       model=provider.model, mock=is_mock,
                                       route=route.chain_key, route_index=idx,
                                       attempts=attempts, error=fatal)
                last_error = fatal
                if fatal.kind in ("auth", "no_key", "config"):
                    self.registry.mark_unavailable(step.provider,
                                                   "%s: %s" % (fatal.kind, fatal.message[:120]))
                continue

            attempts.append(Attempt(idx, step.provider, provider.model, ok=True,
                                    size="%dx%d" % (width, height), n=n_total, seed=req.seed,
                                    mock=is_mock, degraded=degraded, mode=mode,
                                    cost_cny=cost_total, latency_s=latency_total,
                                    images=collected))
            return CallOutcome(images=collected, provider=step.provider, model=provider.model,
                               mock=is_mock, cost_cny=cost_total,
                               latency_s=time.time() - wall_start, route=route.chain_key,
                               route_index=idx, degraded=degraded, attempts=attempts)

        if last_error is None:
            last_error = ProviderError("unavailable", "no provider in chain could serve the request")
        return CallOutcome(images=[], route=route.chain_key, attempts=attempts,
                           error=last_error, latency_s=time.time() - wall_start)

    # -- internals ----------------------------------------------------------
    def _record(self, req: GenerateRequest, route: Route, route_index: int, provider,
                is_mock: bool, sub: GenerateRequest, quote, *, images, ok: bool,
                error: ProviderError | None = None, latency_s: float = 0.0,
                cost_cny: float | None = None, prompt_id: str = "", mode: str = "",
                n: int = 0, retries: int = 0, meta: dict | None = None) -> dict:
        free_tier = bool((meta or {}).get("free_tier")) and float(cost_cny or 0.0) == 0.0
        rec = {
            "run_id": self.run_id,
            "batch": self.batch,
            "task": self.task,
            "prompt_id": prompt_id or req.extra.get("prompt_id"),
            "provider": provider.name,
            "model": provider.model,
            "size": sub.size,
            "n": int(n or sub.n),
            "images": len(images or []),
            "cost_cny": float(cost_cny if cost_cny is not None else 0.0),
            "estimate_cny": float(quote.cost_cny),
            "latency_s": round(float(latency_s), 3),
            "ok": bool(ok),
            "error_kind": error.kind if error is not None else None,
            "error": (error.message[:500] if error is not None else None),
            "mock": bool(is_mock),
            # billing: mock=假图 / real=真调用计费 / real-free=真调用但免费额度（成本 0，也不占预算）
            "billing": "mock" if is_mock else ("real-free" if free_tier else "real"),
            "free_tier": bool(free_tier),
            "asset_class": route.asset_class,
            "tier": route.tier,
            "route": route.chain_key,
            "route_index": int(route_index),
            "seed": sub.seed,
            "mode": mode or None,
            "retries": int(retries),
            "image_paths": [str(p) for p in (images or [])],
            "price_known": bool(quote.known),
            "price_assumption": bool(quote.assumption),
        }
        if meta:
            rec["provider_meta"] = {k: v for k, v in meta.items() if k != "price"}
        return self.ledger.append(rec)


__all__ = ["GenerationClient", "CallOutcome", "Attempt"]
