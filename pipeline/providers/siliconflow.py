#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""硅基流动 SiliconFlow 适配器（pipeline/providers/siliconflow.py）.

端点：POST {base_url}/v1/images/generations（同步）
鉴权：Authorization: Bearer $SILICONFLOW_API_KEY
返回：{ "images": [ {"url": "..."} ] }（兼容 data[].url / b64_json）

用途：低价档（Kolors / FLUX.1-schnell）、UI/图标主用量；上限一般 1024。
img2img：部分模型接受 image 字段（data URL），标为能力但有 verify 待实测。
"""
from __future__ import annotations

from .base import Capability, GenerateRequest, GenerateResult, Provider, ProviderError, Pricing
from .remote import api_error_text, auth_headers, extract_image_refs, save_refs


class SiliconFlowProvider(Provider):
    name = "siliconflow"
    caps = Capability(supports_ref_images=True, max_ref_images=1, supports_negative=True,
                      supports_transparent=False, supports_async=False, max_n=4,
                      max_side_px=1024, sizes=(),
                      notes="1024 上限；同步；部分模型支持 image 字段做 img2img（待实测）。")

    def __init__(self, *, api_key: str, model: str, pricing: Pricing | None = None,
                 base_url: str = "https://api.siliconflow.cn",
                 endpoint: str = "/v1/images/generations", timeout_s: float = 120,
                 rate: dict | None = None, params: dict | None = None, config: dict | None = None):
        super().__init__(model=model, pricing=pricing, timeout_s=timeout_s, rate=rate,
                         params=params, note="siliconflow", config=config)
        self.api_key = str(api_key or "")
        self.base_url = str(base_url).rstrip("/")
        self.endpoint = endpoint

    @property
    def url(self) -> str:
        return self.base_url + self.endpoint

    def available(self) -> tuple:
        if not self.api_key:
            return False, "SILICONFLOW_API_KEY not set"
        return True, ""

    def generate(self, req: GenerateRequest) -> GenerateResult:
        import time

        if not self.api_key:
            raise ProviderError("no_key", "SILICONFLOW_API_KEY not set", provider=self.name,
                                model=self.model)
        problems = [p for p in self.supports_request(req)
                    if not p.startswith("negative") and not p.startswith("ref_images")]
        if problems:
            raise ProviderError("invalid_request", "; ".join(problems), provider=self.name,
                                model=self.model)
        n = max(1, min(int(req.n or 1), self.caps.max_n))
        requested_size = req.size
        effective_size = requested_size
        if "Kolors" in self.model and requested_size not in ("1024x1024", ""):
            effective_size = "1024x1024"
        body = {"model": self.model, "prompt": req.prompt, "image_size": effective_size,
                "batch_size": n}
        if req.negative and self.caps.supports_negative:
            body["negative_prompt"] = req.negative
        if req.seed is not None:
            body["seed"] = int(req.seed)
        for key in ("num_inference_steps", "guidance_scale", "num_inference_steps", "cfg_scale"):
            if self.params.get(key) is not None:
                body[key] = self.params[key]
        if req.ref_images:
            from .base import image_file_to_data_url
            body["image"] = image_file_to_data_url(req.ref_images[0])

        started = time.time()
        with self.limiter:
            payload = self.http.request_json("POST", self.url,
                                             headers=auth_headers(self.api_key), json_body=body)
        err = api_error_text(payload) if isinstance(payload, dict) else ""
        refs = extract_image_refs(payload)
        if not refs:
            raise ProviderError("server", "siliconflow returned no images: %s" % (err or str(payload)[:300]),
                                provider=self.name, model=self.model, retryable=True)
        images = save_refs(self.http, refs, req, self.name,
                           dest_fn=lambda i: self.out_path(req, i))
        return self._finalize(images, req, started=started, mode="sync",
                              meta={"endpoint": self.url, "n": n,
                                    "ref_images_used": len(req.ref_images),
                                    "timings": (payload.get("timings") if isinstance(payload, dict) else None),
                                    "seed": body.get("seed")})


__all__ = ["SiliconFlowProvider"]
