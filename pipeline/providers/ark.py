#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""火山方舟 Seedream 适配器（pipeline/providers/ark.py）.

端点：POST {base_url}/api/v3/images/generations
鉴权：Authorization: Bearer $ARK_API_KEY
同步返回：{ "data": [ {"url": "..."} ] }（也兼容 b64_json / images[].url 等变体）

已知约束（来自项目《二次元AI美术技术调研》）
  * Seedream API 没有 negative 字段：负向约束要写进正向 prompt（prompt_lib 已内嵌
    "no text, no watermark" 之类）。本适配器默认丢弃 negative，并在 result.meta 里记 dropped。
  * 参考图（img2img）：4.0/5.5 支持多参考（上限 10）；3.0 不支持。字段名按 image（URL 或 data URL），
    首次上线必须用真 key 验证一次（本仓库无 key，未验证 -> pricing.json verified=false）。
  * 4.0 支持组图（一次请求 <=15 张）；本适配器 n 上限取 min(caps.max_n, 4) 保守值。

错误映射：401/403=no_key/auth；429=rate_limit（读 Retry-After）；5xx=server；4xx=invalid_request。
"""
from __future__ import annotations

from .base import Capability, GenerateRequest, GenerateResult, Provider, ProviderError, Pricing
from .remote import api_error_text, auth_headers, extract_image_refs, save_refs


class ArkProvider(Provider):
    name = "ark"
    caps = Capability(supports_ref_images=True, max_ref_images=10, supports_negative=False,
                      supports_transparent=True, supports_async=False, max_n=4,
                      max_side_px=2048, sizes=(),
                      notes="Seedream 3.0/4.0/5.5；无 negative 字段；2K 上限；5.5 原生 RGBA。")

    def __init__(self, *, api_key: str, model: str, pricing: Pricing | None = None,
                 base_url: str = "https://ark.cn-beijing.volces.com",
                 endpoint: str = "/api/v3/images/generations", timeout_s: float = 180,
                 rate: dict | None = None, params: dict | None = None, config: dict | None = None):
        super().__init__(model=model, pricing=pricing, timeout_s=timeout_s, rate=rate,
                         params=params, note="ark seedream", config=config)
        self.api_key = str(api_key or "")
        self.base_url = str(base_url).rstrip("/")
        self.endpoint = endpoint

    @property
    def url(self) -> str:
        return self.base_url + self.endpoint

    def available(self) -> tuple:
        if not self.api_key:
            return False, "ARK_API_KEY not set"
        return True, ""

    def generate(self, req: GenerateRequest) -> GenerateResult:
        import time

        if not self.api_key:
            raise ProviderError("no_key", "ARK_API_KEY not set", provider=self.name, model=self.model)
        problems = [p for p in self.supports_request(req) if not p.startswith("negative")]
        if any("size" in p for p in problems):
            raise ProviderError("invalid_request", "; ".join(problems), provider=self.name,
                                model=self.model)
        if req.ref_images and not self.caps.supports_ref_images:
            raise ProviderError("unsupported", "ref_images unsupported by %s" % self.model,
                                provider=self.name, model=self.model)

        n = max(1, min(int(req.n or 1), self.caps.max_n))
        body = {"model": self.model, "prompt": req.prompt, "size": req.size, "n": n,
                "response_format": self.params.get("response_format", "url"),
                "watermark": bool(self.params.get("watermark", False))}
        if req.seed is not None:
            body["seed"] = int(req.seed)
        if self.params.get("send_negative") and req.negative:
            body["negative_prompt"] = req.negative
        if req.ref_images:
            from .base import image_file_to_data_url
            body["image"] = [image_file_to_data_url(p) for p in req.ref_images[: self.caps.max_ref_images]]

        started = time.time()
        with self.limiter:
            payload = self.http.request_json("POST", self.url,
                                             headers=auth_headers(self.api_key), json_body=body)
        err = api_error_text(payload) if isinstance(payload, dict) and payload.get("error") else ""
        refs = extract_image_refs(payload)
        if not refs:
            raise ProviderError("server", "ark returned no images: %s" % (err or str(payload)[:300]),
                                provider=self.name, model=self.model, retryable=True)
        images = save_refs(self.http, refs, req, self.name,
                           dest_fn=lambda i: self.out_path(req, i))
        return self._finalize(images, req, started=started, mode="sync",
                              meta={"endpoint": self.url, "n": n,
                                    "ref_images_used": len(req.ref_images),
                                    "negative": "sent" if self.params.get("send_negative") and req.negative
                                                else "dropped (unsupported)",
                                    "request_id": (payload.get("id") if isinstance(payload, dict) else None),
                                    "usage": (payload.get("usage") if isinstance(payload, dict) else None)})


__all__ = ["ArkProvider"]
