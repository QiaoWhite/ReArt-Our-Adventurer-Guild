#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Pollinations 免 key 适配器（pipeline/providers/pollinations.py）.

端点：GET https://image.pollinations.ai/prompt/{urlencoded(prompt)}?width&height&seed&model&nologo&enhance
免 key、直接返回图片字节。没有 negative、没有 n，所以：
  * caps.max_n = 1（多张由客户端拆成多次调用）
  * negative 丢弃（写进 meta.dropped）
强限速：默认 min_interval_s=6.0、max_concurrency=1。只用于草稿/填充，绝不当主力。

合规：pollinations 是社区免费服务，有公开使用条款与限速；不注册、不绕过它的任何限制，
超限会在本层直接 429 -> rate_limit，客户端退避或换 provider。
"""
from __future__ import annotations

import time
import urllib.parse

from .base import (Capability, GenerateRequest, GenerateResult, Provider, ProviderError, Pricing,
                   save_image_bytes)


class PollinationsProvider(Provider):
    name = "pollinations"
    caps = Capability(supports_ref_images=False, max_ref_images=0, supports_negative=False,
                      supports_transparent=False, supports_async=False, max_n=1,
                      max_side_px=1536, sizes=(),
                      notes="免 key；强限速；只适合草稿/填充。")

    def __init__(self, *, model: str, pricing: Pricing | None = None,
                 base_url: str = "https://image.pollinations.ai",
                 endpoint: str = "/prompt/{prompt}", timeout_s: float = 180,
                 rate: dict | None = None, params: dict | None = None,
                 config: dict | None = None, api_key: str = ""):
        super().__init__(model=model, pricing=pricing, timeout_s=timeout_s, rate=rate,
                         params=params, note="pollinations (keyless)", config=config)
        self.base_url = str(base_url).rstrip("/")
        self.endpoint = endpoint
        self.api_key = str(api_key or "")

    def available(self) -> tuple:
        return True, "keyless"

    def _url(self, req: GenerateRequest, seed: int) -> str:
        prompt = urllib.parse.quote(str(req.prompt)[:1200], safe="")
        path = self.endpoint.replace("{prompt}", prompt)
        query = {"width": req.width, "height": req.height, "seed": seed, "model": self.model}
        for key, default in (("nologo", True), ("enhance", False), ("safe", False)):
            query[key] = self.params.get(key, default)
        return self.base_url + path + "?" + urllib.parse.urlencode(
            {k: ("true" if v is True else "false" if v is False else v) for k, v in query.items()})

    def generate(self, req: GenerateRequest) -> GenerateResult:
        started = time.time()
        n = max(1, min(int(req.n or 1), self.caps.max_n))
        base_seed = int(req.seed) if req.seed is not None else int(time.time()) % 100000
        images = []
        for i in range(n):
            url = self._url(req, base_seed + i)
            with self.limiter:
                resp = self.http.request("GET", url, headers={"Accept": "image/*"})
            images.append(save_image_bytes(resp.body, self.out_path(req, i)))
        dropped = ["negative"] if req.negative else []
        return self._finalize(images, req, started=started, mode="sync",
                              meta={"url": self._url(req, base_seed), "n": n,
                                    "dropped": dropped, "seed": base_seed})


__all__ = ["PollinationsProvider"]
