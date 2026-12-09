#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""智谱 BigModel CogView-3-Flash 适配器（pipeline/providers/zhipu.py）.

端点：POST https://open.bigmodel.cn/api/paas/v4/images/generations（同步）
鉴权：Authorization: Bearer $ZHIPU_API_KEY
请求：{"model":"cogview-3-flash","prompt":"...","size":"1024x1024"}
返回：{"created":..., "data":[{"url":"https://..."}], "id":..., "request_id":...}
实测（2026-12-10，免费档）：HTTP 200，7.7s，1024x1024 RGB（URL 实际是 JPEG 字节），
**右下角带「AI生成」水印**（URL host 含 maas-watermark-prod）；URL 无 expires 签名疑虑但会过期。

能力/约束
  * 免费档只用于草稿/候选：产出必须过 watermark.detect()，watermark=true 的图 manifest 里
    final.allowed=false，禁止自动进成品（成品仍走本地 ComfyUI）。
  * 无 negative 字段（负向约束写进正向 prompt）。
  * 无 img2img / 参考图（CogView-3-Flash 只文生图）。
  * 尺寸：官方可选 1024x1024 / 768x1344 / 864x1152 / 1344x768 / 1152x864 / 1440x720 / 720x1440；
    请求 512/768 图标时先按官方尺寸生成（最近面积），再由本适配器 LANCZOS 缩到目标尺寸，
    meta 里同时记录 served_size / delivered_size，避免"以为出的是 512 其实是 1024"。
  * 免费额度有限速：默认 min_interval_s=1.0、max_concurrency=1。
"""
from __future__ import annotations

import time
from pathlib import Path

from .base import Capability, GenerateRequest, GenerateResult, Provider, ProviderError, Pricing
from .remote import api_error_text, auth_headers, extract_image_refs, save_refs

COGVIEW_SIZES = ("1024x1024", "768x1344", "864x1152", "1344x768", "1152x864",
                 "1440x720", "720x1440")


class ZhipuProvider(Provider):
    name = "zhipu"
    caps = Capability(supports_ref_images=False, max_ref_images=0, supports_negative=False,
                      supports_transparent=False, supports_async=False, max_n=1,
                      max_side_px=1440, sizes=(),
                      notes="CogView-3-Flash 免费档：只文生图、无 negative、右下角 AI生成 水印；仅草稿/候选。"
                            "官方尺寸 1024x1024/768x1344/864x1152/1344x768/1152x864/1440x720/720x1440；"
                            "请求其他尺寸时按面积取最近官方尺寸生成，再本地缩到目标尺寸（meta 记录 served/delivered）。")

    def __init__(self, *, api_key: str, model: str, pricing: Pricing | None = None,
                 base_url: str = "https://open.bigmodel.cn",
                 endpoint: str = "/api/paas/v4/images/generations",
                 timeout_s: float = 180, rate: dict | None = None, params: dict | None = None,
                 config: dict | None = None, free_tier: bool = True):
        super().__init__(model=model, pricing=pricing, timeout_s=timeout_s, rate=rate,
                         params=params, note="zhipu cogview (free, watermarked)", config=config)
        self.api_key = str(api_key or "")
        self.base_url = str(base_url).rstrip("/")
        self.endpoint = endpoint
        self.free_tier = bool(free_tier)

    @property
    def url(self) -> str:
        return self.base_url + self.endpoint

    def available(self) -> tuple:
        if not self.api_key:
            return False, "ZHIPU_API_KEY not set"
        return True, ""

    # -- capability negotiation --------------------------------------------
    def plan_size(self, width: int, height: int) -> tuple:
        """返回 (served_w, served_h, delivered_w, delivered_h, resized: bool)。

        CogView-3-Flash 只接受官方尺寸；请求 512/768 图标时按面积取最近官方尺寸生成，
        再由本地 LANCZOS 缩到目标尺寸，避免"以为出的是 512 其实是 1024"。
        """
        req_w, req_h = int(width), int(height)
        served = "%dx%d" % (req_w, req_h)
        if served not in COGVIEW_SIZES:
            want = req_w * req_h
            square_pref = abs(req_w - req_h) <= max(8, int(0.1 * max(req_w, req_h)))

            def area(s):
                w, h = (int(x) for x in s.split("x"))
                return w * h

            def cost(s):
                w, h = (int(x) for x in s.split("x"))
                penalty = 0.0 if (not square_pref or w == h) else 1e6
                return abs(area(s) - want) + penalty

            served = min(COGVIEW_SIZES, key=cost)
        sw, sh = (int(x) for x in served.split("x"))
        if (sw, sh) == (req_w, req_h):
            return sw, sh, sw, sh, False
        if not bool(self.params.get("resize_to_request", True)):
            return sw, sh, sw, sh, False
        return sw, sh, req_w, req_h, True

    def generate(self, req: GenerateRequest) -> GenerateResult:
        import time as _time

        if not self.api_key:
            raise ProviderError("no_key", "ZHIPU_API_KEY not set", provider=self.name,
                                model=self.model)
        sw, sh, dw, dh, resized = self.plan_size(req.width, req.height)
        if req.ref_images:
            raise ProviderError("unsupported", "cogview-3-flash does not accept reference images",
                                provider=self.name, model=self.model)
        n = max(1, min(int(req.n or 1), self.caps.max_n))
        body = {"model": self.model, "prompt": req.prompt, "size": "%dx%d" % (sw, sh)}
        if req.seed is not None and self.params.get("send_seed", False):
            body["seed"] = int(req.seed)  # 免费档不保证支持，默认不发
        if self.params.get("send_negative") and req.negative:
            body["negative_prompt"] = req.negative

        started = _time.time()
        with self.limiter:
            payload = self.http.request_json("POST", self.url,
                                             headers=auth_headers(self.api_key), json_body=body)
        err = api_error_text(payload) if isinstance(payload, dict) else ""
        if isinstance(payload, dict) and payload.get("error"):
            raise ProviderError("invalid_request" if "balance" in err.lower() else "server",
                                "zhipu error: %s" % (err or str(payload)[:300]),
                                provider=self.name, model=self.model,
                                retryable=("balance" not in err.lower()))
        refs = extract_image_refs(payload)
        if not refs:
            raise ProviderError("server", "zhipu returned no image: %s" % (err or str(payload)[:300]),
                                provider=self.name, model=self.model, retryable=True)
        images = save_refs(self.http, refs, req, self.name,
                           dest_fn=lambda i: self.out_path(req, i))

        # 本地缩放到请求尺寸（官方尺寸 -> 目标尺寸）
        if resized:
            from PIL import Image
            for p in images:
                with Image.open(p) as im:
                    im = im.convert("RGB").resize((dw, dh), Image.LANCZOS)
                im.save(p, format="PNG")

        url = refs[0][1] if refs and refs[0][0] == "url" else None
        meta = {"endpoint": self.url, "n": n,
                "served_size": "%dx%d" % (sw, sh),
                "delivered_size": "%dx%d" % (dw, dh),
                "resized_locally": bool(resized),
                "watermark_expected": True,
                "watermark_source_hint": (url.split("?")[0][-60:] if url else None),
                "negative": "dropped (unsupported)",
                "request_id": payload.get("request_id") if isinstance(payload, dict) else None,
                "free_tier": self.free_tier}
        return self._finalize(images, req, started=started, mode="sync", meta=meta)


__all__ = ["ZhipuProvider", "COGVIEW_SIZES"]
