#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""路由策略（pipeline/providers/routing.py）.

routing.json 结构
  budget        预算闸门（budget_cny / per_call_max_cny / include_mock / require_known_price）
  defaults      重试/超时/并发默认值
  tiers         cheap / standard / premium（质量档）
  asset_classes icon / ui / character / monster / scene（尺寸与 n 的档位、QA 配置、prompt_set）
  chains        "asset_class:tier" -> [provider:model, {provider, model, size, n, degrade}]

解析规则
  * 尺寸：调用方显式 width/height > chain step 的 size > asset_class.size_by_tier[tier] > defaults
  * 张数：调用方 n > chain step 的 n > asset_class.n_by_tier[tier] > defaults.n_default
  * 顺序即 fallback 顺序；最后一级通常是 comfy-local（本机兜底）。
  * step.degrade=true 表示"这个提供商做不到目标尺寸时允许降级到它支持的最大尺寸"，
    否则直接跳过该 step（宁可换 provider 也不悄悄降质）。
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from .base import HERE, Pricing, parse_size, read_json


class RoutingError(Exception):
    pass


@dataclass(frozen=True)
class RouteStep:
    provider: str
    model: str | None = None
    width: int | None = None
    height: int | None = None
    n: int | None = None
    degrade: bool = False
    extra: dict = field(default_factory=dict)
    raw: str = ""

    @property
    def label(self) -> str:
        return "%s:%s" % (self.provider, self.model or "-")

    def to_dict(self) -> dict:
        return {"provider": self.provider, "model": self.model,
                "size": ("%dx%d" % (self.width, self.height)) if self.width and self.height else None,
                "n": self.n, "degrade": self.degrade, "label": self.label}


@dataclass(frozen=True)
class Route:
    asset_class: str
    tier: str
    chain_key: str
    width: int
    height: int
    n: int
    steps: tuple
    qa: dict = field(default_factory=dict)
    prompt_set: str = ""
    notes: str = ""

    @property
    def size(self) -> str:
        return "%dx%d" % (self.width, self.height)

    def to_dict(self) -> dict:
        return {"asset_class": self.asset_class, "tier": self.tier, "chain_key": self.chain_key,
                "size": self.size, "n": self.n, "prompt_set": self.prompt_set,
                "steps": [s.to_dict() for s in self.steps], "qa": self.qa, "notes": self.notes}


class Routing:
    """routing.json 的只读视图 + 解析器。"""

    SCHEMA = "guildrepaint.providers.routing/1"

    def __init__(self, doc: dict, path=None):
        if not isinstance(doc, dict):
            raise RoutingError("routing config must be a JSON object")
        self.doc = doc
        self.path = Path(path) if path else None
        self.defaults = dict(doc.get("defaults") or {})
        self.budget = dict(doc.get("budget") or {})
        self.tiers = dict(doc.get("tiers") or {})
        self.asset_classes = dict(doc.get("asset_classes") or {})
        self.chains = dict(doc.get("chains") or {})

    @classmethod
    def load(cls, path=None) -> "Routing":
        p = Path(path or os.environ.get("GUILDREPAINT_ROUTING") or (HERE / "routing.json"))
        if not p.is_file():
            raise RoutingError("routing config not found: %s" % p)
        return cls(read_json(p), p)

    # -- introspection ------------------------------------------------------
    def class_names(self) -> list:
        return sorted(self.asset_classes)

    def tier_names(self) -> list:
        return sorted(self.tiers)

    def chain_keys(self) -> list:
        return sorted(self.chains)

    def budget_cny(self, override=None) -> float | None:
        if override is not None:
            return float(override)
        env = self.budget.get("env_override")
        if env and os.environ.get(env):
            try:
                return float(os.environ[env])
            except ValueError:
                pass
        value = self.budget.get("budget_cny")
        return None if value is None else float(value)

    def per_call_max_cny(self) -> float | None:
        value = self.budget.get("per_call_max_cny")
        return None if value is None else float(value)

    def include_mock_in_budget(self) -> bool:
        return bool(self.budget.get("include_mock", False))

    def require_known_price(self) -> bool:
        return bool(self.budget.get("require_known_price", True))

    def retry_policy_kwargs(self) -> dict:
        return {"max_retries": int(self.defaults.get("max_retries", 2)),
                "base_delay_s": float(self.defaults.get("retry_base_s", 1.5)),
                "max_delay_s": float(self.defaults.get("retry_max_s", 8.0))}

    def max_workers(self) -> int:
        return max(1, int(self.defaults.get("max_workers", 2)))

    # -- resolution ---------------------------------------------------------
    def resolve(self, asset_class: str, tier: str = "standard", *, width: int | None = None,
                height: int | None = None, n: int | None = None) -> Route:
        cname = str(asset_class or "").strip()
        if cname not in self.asset_classes:
            raise RoutingError("unknown asset_class %r (known: %s)" % (
                asset_class, ", ".join(self.class_names())))
        if tier not in self.tiers:
            raise RoutingError("unknown tier %r (known: %s)" % (tier, ", ".join(self.tier_names())))
        cdoc = self.asset_classes[cname]
        key = "%s:%s" % (cname, tier)
        raw_chain = self.chains.get(key)
        if not raw_chain:
            raise RoutingError("no chain for %s (add chains[%s] in routing.json)" % (key, key))

        if width is None or height is None:
            side = (cdoc.get("size_by_tier") or {}).get(tier)
            if side is None:
                side = self.defaults.get("size", 1024)
            w, h = parse_size(side)
            width = w if width is None else width
            height = h if height is None else height
        if n is None:
            n = int((cdoc.get("n_by_tier") or {}).get(tier, self.defaults.get("n_default", 1)))
        steps = tuple(self._parse_step(item, key) for item in raw_chain)
        if not steps:
            raise RoutingError("empty chain for %s" % key)
        return Route(asset_class=cname, tier=tier, chain_key=key,
                     width=int(width), height=int(height), n=max(1, int(n)), steps=steps,
                     qa=dict(cdoc.get("qa") or {}), prompt_set=str(cdoc.get("prompt_set") or ""),
                     notes=str(cdoc.get("notes") or ""))

    def _parse_step(self, item, key: str) -> RouteStep:
        if isinstance(item, str):
            provider, _, model = item.partition(":")
            if not provider:
                raise RoutingError("bad chain step in %s: %r" % (key, item))
            return RouteStep(provider=provider.strip(), model=(model.strip() or None), raw=item)
        if not isinstance(item, dict) or not item.get("provider"):
            raise RoutingError("bad chain step in %s: %r" % (key, item))
        width = height = None
        if item.get("size") is not None:
            width, height = parse_size(item["size"])
        return RouteStep(provider=str(item["provider"]).strip(),
                         model=(str(item["model"]).strip() if item.get("model") else None),
                         width=width, height=height,
                         n=(int(item["n"]) if item.get("n") is not None else None),
                         degrade=bool(item.get("degrade", False)),
                         extra=dict(item.get("params") or {}), raw=str(item))

    # -- validation ---------------------------------------------------------
    def validate(self, pricing: Pricing | None = None, caps_by_provider: dict | None = None) -> list:
        """返回问题列表（level=error 阻断，level=warn 只提示）。"""
        problems = []

        def err(msg):
            problems.append({"level": "error", "msg": msg})

        def warn(msg):
            problems.append({"level": "warn", "msg": msg})

        if not self.asset_classes:
            err("no asset_classes")
        if not self.tiers:
            err("no tiers")
        if not self.chains:
            err("no chains")
        for cname in self.class_names():
            for tier in self.tier_names():
                key = "%s:%s" % (cname, tier)
                if key not in self.chains:
                    err("missing chain %s" % key)
                    continue
                try:
                    route = self.resolve(cname, tier)
                except RoutingError as exc:
                    err(str(exc))
                    continue
                for idx, step in enumerate(route.steps):
                    if step.provider == "local":
                        warn("%s step %d uses legacy name 'local' (use comfy-local)" % (key, idx + 1))
                    if pricing is not None and step.model:
                        quote = pricing.price(step.provider, step.model, route.width, route.height, 1)
                        if not quote.known:
                            warn("%s step %d: %s has no price in pricing.json" % (key, idx + 1, step.label))
                    if caps_by_provider and step.provider not in caps_by_provider:
                        err("%s step %d: unknown provider %r" % (key, idx + 1, step.provider))
        for key in self.chain_keys():
            if ":" not in key:
                warn("chain key %r is not asset_class:tier" % key)
                continue
            cname, _, tier = key.partition(":")
            if cname not in self.asset_classes:
                warn("chain %s references unknown asset_class %r" % (key, cname))
            if tier not in self.tiers:
                warn("chain %s references unknown tier %r" % (key, tier))
        for cname, cdoc in self.asset_classes.items():
            for tier in (cdoc.get("size_by_tier") or {}):
                if tier not in self.tiers:
                    warn("%s.size_by_tier has unknown tier %r" % (cname, tier))
        return problems

    def describe(self) -> dict:
        rows = []
        for cname in self.class_names():
            for tier in self.tier_names():
                key = "%s:%s" % (cname, tier)
                if key not in self.chains:
                    continue
                route = self.resolve(cname, tier)
                rows.append(route.to_dict())
        return {"schema": self.SCHEMA, "file": str(self.path) if self.path else None,
                "budget": self.budget, "tiers": self.tiers,
                "classes": {k: {kk: vv for kk, vv in v.items() if kk != "qa"}
                            for k, v in self.asset_classes.items()},
                "routes": rows}


__all__ = ["Routing", "RoutingError", "Route", "RouteStep"]
