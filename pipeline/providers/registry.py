#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""provider 注册表与安全闸门（pipeline/providers/registry.py）.

职责
  * 读 providers.json（端点 / 环境变量 / 限速 / paused / gate_flag）。
  * 决定每个 provider 走【真实实例】还是【mock 替身】：
      - force_mock 参数（selftest 用）
      - enabled=false -> 不可用
      - 需要 key 但环境变量为空 -> mock
      - 未显式允许联网（GUILDREPAINT_ALLOW_NETWORK=1 / allow_network=True）-> mock
      - comfy-local paused=true -> mock
    mock 的 reason 会写进 manifest / ledger，保证"这是假图"一眼可见。
  * effective(name, model)：按 route step 的 model 取实例 —— 真实 provider 的
    model 来自 routing（同 provider 可能配多个模型），mock 也造一份同能力替身，
    这样 mock 记录里的 model/价格与真实配置一致。

安全边界：默认 allow_network=False —— 没有 key 时不但不发请求，连 comfy-local 的健康探测
都不做（构造期不探测），彻底满足"不得真调用"。
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from .base import Capability, HERE, Pricing, Provider, ProviderError, read_json
from .ark import ArkProvider
from .comfy_local import ComfyLocalProvider
from .mock import MockProvider
from .modelscope import ModelScopeProvider
from .zhipu import ZhipuProvider
from .pollinations import PollinationsProvider
from .siliconflow import SiliconFlowProvider

PROVIDERS_FILE = HERE / "providers.json"
ALLOW_NETWORK_ENV = "GUILDREPAINT_ALLOW_NETWORK"

# provider 能力（与各 adapter 的 caps 保持一致；mock 也复用同一份）
CAPS = {
    "ark": Capability(supports_ref_images=True, max_ref_images=10, supports_negative=False,
                      supports_transparent=True, supports_async=False, max_n=4,
                      max_side_px=2048, sizes=(),
                      notes="Seedream 3.0/4.0/5.5；无 negative；2K 上限。"),
    "siliconflow": Capability(supports_ref_images=True, max_ref_images=1, supports_negative=True,
                              supports_transparent=False, supports_async=False, max_n=4,
                              max_side_px=1024, sizes=(),
                              notes="1024 上限；同步；img2img 待实测。"),
    "modelscope": Capability(supports_ref_images=False, max_ref_images=0, supports_negative=True,
                             supports_transparent=False, supports_async=True, max_n=4,
                             max_side_px=1024, sizes=(),
                             notes="异步 submit+poll；免费额度限速。"),
    "pollinations": Capability(supports_ref_images=False, max_ref_images=0, supports_negative=False,
                               supports_transparent=False, supports_async=False, max_n=1,
                               max_side_px=1536, sizes=(),
                               notes="免 key；强限速；只做草稿。"),
    "comfy-local": Capability(supports_ref_images=False, max_ref_images=0, supports_negative=True,
                              supports_transparent=False, supports_async=True, max_n=4,
                              max_side_px=1536, sizes=(),
                              notes="本机 SDXL；GPU 共享，兜底通道。"),
    "zhipu": Capability(supports_ref_images=False, max_ref_images=0, supports_negative=False,
                        supports_transparent=False, supports_async=False, max_n=1,
                        max_side_px=1440, sizes=(),
                        notes="CogView-3-Flash 免费档：右下角 AI生成 水印；仅草稿/候选。"
                              "官方尺寸有限，请求 512/768 时适配器按面积取官方尺寸生成再本地缩放。"),
}

REAL_CLASSES = {
    "ark": ArkProvider,
    "siliconflow": SiliconFlowProvider,
    "modelscope": ModelScopeProvider,
    "pollinations": PollinationsProvider,
    "comfy_local": ComfyLocalProvider,
    "comfy-local": ComfyLocalProvider,
    "zhipu": ZhipuProvider,
}


def _truthy(value) -> bool:
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def load_providers_config(path=None) -> dict:
    p = Path(path or os.environ.get("GUILDREPAINT_PROVIDERS") or PROVIDERS_FILE)
    if not p.is_file():
        raise ProviderError("config", "providers config not found: %s" % p)
    return read_json(p)


@dataclass
class ProviderRuntime:
    name: str
    provider: Provider
    mock: bool
    reason: str
    enabled: bool
    available: bool
    api_key_env: str | None = None
    kind: str = ""
    cfg: dict = field(default_factory=dict)
    disabled: bool = False

    def to_dict(self) -> dict:
        return {"name": self.name, "kind": self.kind, "mock": self.mock,
                "enabled": self.enabled, "available": self.available,
                "disabled": self.disabled,
                "reason": self.reason or None, "api_key_env": self.api_key_env,
                "model": getattr(self.provider, "model", None),
                "capability": self.provider.caps.to_dict()}


class Registry:
    def __init__(self, path=None, *, allow_network: bool | None = None,
                 pricing: Pricing | None = None, force_mock=(), logger=None):
        self.doc = load_providers_config(path)
        self.path = path
        self.pricing = pricing or Pricing.load()
        if allow_network is None:
            env_name = self.doc.get("allow_network_env") or ALLOW_NETWORK_ENV
            allow_network = _truthy(os.environ.get(env_name, ""))
        self.allow_network = bool(allow_network)
        self.force_mock = {str(n) for n in (force_mock or ())}
        self.logger = logger or (lambda *a, **k: None)
        self.runtimes = {}
        self._cache = {}
        for name, cfg in (self.doc.get("providers") or {}).items():
            self.runtimes[name] = self._build(name, cfg)

    # -- construction -------------------------------------------------------
    def _api_key(self, cfg: dict) -> str:
        env = cfg.get("api_key_env")
        return os.environ.get(str(env), "") if env else ""

    def _mock_reason(self, name: str, cfg: dict) -> tuple:
        """返回 (mock?, reason)。"""
        kind = str(cfg.get("kind") or name)
        if not bool(cfg.get("enabled", True)):
            return True, "disabled in providers.json"
        if name in self.force_mock:
            return True, "force_mock"
        env = cfg.get("api_key_env")
        if env and not self._api_key(cfg):
            return True, "%s not set" % env
        if bool(cfg.get("paused", False)):
            return True, "paused=true"
        if not self.allow_network:
            env_name = self.doc.get("allow_network_env") or ALLOW_NETWORK_ENV
            return True, "network disabled (set %s=1)" % env_name
        return False, ""

    def _kwargs(self, name: str, kind: str, cfg: dict, model: str) -> dict:
        rate = cfg.get("rate") or {}
        params = cfg.get("params") or {}
        api_key = self._api_key(cfg)
        kwargs = {"model": model, "pricing": self.pricing, "rate": rate,
                  "params": params, "config": cfg}
        if kind == "ark":
            kwargs.update(api_key=api_key, base_url=cfg.get("base_url"),
                          endpoint=cfg.get("endpoint", "/api/v3/images/generations"),
                          timeout_s=cfg.get("timeout_s", 180))
        elif kind == "siliconflow":
            kwargs.update(api_key=api_key, base_url=cfg.get("base_url"),
                          endpoint=cfg.get("endpoint", "/v1/images/generations"),
                          timeout_s=cfg.get("timeout_s", 120))
        elif kind == "modelscope":
            kwargs.update(api_key=api_key, base_url=cfg.get("base_url"),
                          endpoint=cfg.get("endpoint", "/v1/images/generations"),
                          task_endpoint=cfg.get("task_endpoint", "/v1/tasks/{task_id}"),
                          timeout_s=cfg.get("timeout_s", 90),
                          poll_interval_s=cfg.get("poll_interval_s", 3.0),
                          poll_timeout_s=cfg.get("poll_timeout_s", 240))
        elif kind == "pollinations":
            kwargs.update(base_url=cfg.get("base_url"),
                          endpoint=cfg.get("endpoint", "/prompt/{prompt}"),
                          timeout_s=cfg.get("timeout_s", 180))
        elif kind == "comfy_local":
            kwargs.update(base_url=cfg.get("base_url", "http://127.0.0.1:8188"),
                          workflow=cfg.get("workflow", "workflows/txt2img_sdxl.json"),
                          timeout_s=cfg.get("timeout_s", 60),
                          poll_interval_s=cfg.get("poll_interval_s", 1.0),
                          poll_timeout_s=cfg.get("poll_timeout_s", 900),
                          paused=bool(cfg.get("paused", False)),
                          gate_flag=cfg.get("gate_flag"))
        elif kind == "zhipu":
            kwargs.update(api_key=api_key, base_url=cfg.get("base_url"),
                          endpoint=cfg.get("endpoint", "/api/paas/v4/images/generations"),
                          timeout_s=cfg.get("timeout_s", 180),
                          free_tier=bool(cfg.get("free_tier", True)))
        return kwargs

    def _build(self, name: str, cfg: dict) -> ProviderRuntime:
        kind = str(cfg.get("kind") or name)
        caps = CAPS.get(name) or CAPS.get(kind) or Capability()
        default_model = str(cfg.get("default_model") or "")
        key_env = cfg.get("api_key_env")
        mock, reason = self._mock_reason(name, cfg)
        if mock:
            provider = MockProvider(name, model=default_model, caps=caps, pricing=self.pricing,
                                    reason=reason, config=cfg,
                                    latency_s=float(cfg.get("mock_latency_s", 0.02)))
            is_disabled = not bool(cfg.get("enabled", True))
            return ProviderRuntime(name=name, provider=provider, mock=True, reason=reason,
                                   enabled=not is_disabled, available=not is_disabled,
                                   api_key_env=key_env, kind=kind, cfg=cfg,
                                   disabled=is_disabled)
        cls = REAL_CLASSES.get(kind) or REAL_CLASSES.get(name)
        if cls is None:
            raise ProviderError("config", "unknown provider kind %r for %r" % (kind, name))
        provider = cls(**self._kwargs(name, kind, cfg, default_model))
        ok, why = provider.available()
        return ProviderRuntime(name=name, provider=provider, mock=False, reason=("" if ok else why),
                               enabled=True, available=bool(ok), api_key_env=key_env, kind=kind,
                               cfg=cfg)

    # -- access -------------------------------------------------------------
    def names(self) -> list:
        return sorted(self.runtimes)

    def get(self, name: str):
        return self.runtimes.get(str(name))

    def caps_by_provider(self) -> dict:
        return {name: rt.provider.caps for name, rt in self.runtimes.items()}

    def effective(self, name: str, model: str | None = None):
        """返回 (provider 实例, 是否 mock)；按 step.model 取/造实例。"""
        rt = self.get(name)
        if rt is None:
            return None, False
        want = model or rt.provider.model
        if want == rt.provider.model:
            return rt.provider, rt.mock
        key = (name, want)
        if key in self._cache:
            return self._cache[key], rt.mock
        if rt.mock:
            provider = MockProvider(name, model=want, caps=rt.provider.caps,
                                    pricing=self.pricing, reason=rt.reason, config=rt.cfg,
                                    latency_s=getattr(rt.provider, "latency_s", 0.02))
        else:
            cls = REAL_CLASSES.get(rt.kind) or REAL_CLASSES.get(name)
            provider = cls(**self._kwargs(name, rt.kind, rt.cfg, want))
        self._cache[key] = provider
        return provider, rt.mock

    def mark_unavailable(self, name: str, reason: str) -> None:
        rt = self.get(name)
        if rt is not None:
            rt.available = False
            rt.reason = reason
            self.logger("[registry] %s disabled for this run: %s" % (name, reason))

    def describe(self) -> list:
        return [rt.to_dict() for rt in self.runtimes.values()]

    def summary_line(self) -> str:
        parts = []
        for name in self.names():
            rt = self.runtimes[name]
            if rt.mock:
                tag = "mock(%s)" % rt.reason
            elif rt.available:
                tag = "ok"
            else:
                tag = "down(%s)" % rt.reason
            parts.append("%s=%s" % (name, tag))
        return "  ".join(parts)


__all__ = ["Registry", "ProviderRuntime", "CAPS", "REAL_CLASSES", "load_providers_config",
           "ALLOW_NETWORK_ENV", "PROVIDERS_FILE"]
