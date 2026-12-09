#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""mock provider：没有 key / 未允许联网时的安全替身（pipeline/providers/mock.py）.

规则
  * 绝不发网络请求，绝不排队 GPU。
  * 产出【真 PNG】（PIL 绘制，含结构/边缘/文字），因此仍然能被 qa.py 的机械阈值与
    contact sheet 处理 —— 这样 dry-run 验证的是整条链，而不是"跳过整条链"。
  * 成本按 pricing.json 的【标称价】记录，但账本记录 mock=true / billing=mock，
    预算闸门默认不计 mock 支出（routing.budget.include_mock=false）。

注意：mock 图不是美术，只用于验证管线、价格与路由决策。
"""
from __future__ import annotations

import math
import random
import time
from pathlib import Path

from .base import (Capability, GenerateRequest, GenerateResult, Provider, ProviderError,
                   Pricing, image_size)


# --------------------------------------------------------------------------- painting

def _palette(seed: int) -> dict:
    rng = random.Random(int(seed) ^ 0x5EED)
    hue = rng.random()
    top = (int(40 + 90 * hue), int(30 + 60 * (1 - hue)), int(60 + 80 * hue))
    bottom = (int(90 + 60 * hue), int(70 + 50 * hue), int(30 + 70 * (1 - hue)))
    accent = (int(200 + 55 * rng.random()), int(120 + 100 * rng.random()), int(40 + 180 * rng.random()))
    return {"top": top, "bottom": bottom, "accent": accent, "rng": rng}


def render_mock(path, width: int, height: int, *, seed: int = 0, label: str = "",
                provider: str = "mock", asset_class: str = "") -> Path:
    """画一张确定性的假图：渐变底 + 地平线 + 色块 + 对角条纹 + 文字标签。"""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    width, height = max(64, int(width)), max(64, int(height))
    pal = _palette(seed)
    rng = pal["rng"]

    # 竖向渐变（numpy 一次算完，2048 也不慢）
    y = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None, None]
    top = np.array(pal["top"], dtype=np.float32)[None, None, :]
    bottom = np.array(pal["bottom"], dtype=np.float32)[None, None, :]
    arr = top * (1.0 - y) + bottom * y
    arr = np.repeat(arr, width, axis=1)
    # 地平线亮带
    horizon = int(height * (0.45 + 0.2 * rng.random()))
    band = max(2, height // 90)
    arr[max(0, horizon - band):horizon + band] += np.array([40.0, 45.0, 35.0], dtype=np.float32)
    # 斜条纹（保证 edge_energy 有值）
    xs = np.arange(width, dtype=np.float32)
    stripes = ((xs[None, :] + np.arange(height, dtype=np.float32)[:, None]) % max(24, width // 12)) < 3
    arr[stripes] += np.array([18.0, 16.0, 12.0], dtype=np.float32)
    arr = np.clip(arr, 0, 255).astype(np.uint8)
    im = Image.fromarray(arr, "RGB")

    d = ImageDraw.Draw(im)
    accent = pal["accent"]
    for _ in range(5):
        x0 = rng.randint(0, max(1, width - 8))
        y0 = rng.randint(0, max(1, height - 8))
        w = rng.randint(width // 12, max(width // 12 + 1, width // 3))
        h = rng.randint(height // 12, max(height // 12 + 1, height // 3))
        colour = tuple(int(max(0, min(255, c + rng.randint(-40, 40)))) for c in accent)
        if rng.random() < 0.5:
            d.ellipse([x0, y0, x0 + w, y0 + h], outline=colour, width=max(2, min(width, height) // 90))
        else:
            d.rectangle([x0, y0, x0 + w, y0 + h], outline=colour, width=max(2, min(width, height) // 90))
    # 边框
    d.rectangle([0, 0, width - 1, height - 1], outline=(240, 240, 245), width=max(2, width // 200))

    # 标签文字：provider / model / 尺寸 / seed（用小字号，避免铺满）
    font = None
    for cand in (r"C:/Windows/Fonts/msyh.ttc", r"C:/Windows/Fonts/arial.ttf"):
        try:
            font = ImageFont.truetype(cand, max(12, min(width, height) // 22))
            break
        except Exception:
            continue
    if font is None:
        font = ImageFont.load_default()
    lines = [label or "mock", "%dx%d" % (width, height), "seed %s" % seed]
    text_y = max(8, height // 2 - int(len(lines) * min(width, height) // 40))
    for line in lines[:3]:
        d.text((max(8, width // 30), text_y), str(line)[:60], fill=(250, 245, 235), font=font)
        text_y += max(16, min(width, height) // 22)

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, format="PNG")
    return path


# --------------------------------------------------------------------------- provider

class MockProvider(Provider):
    """把真实 provider 的 name/model/caps/pricing 套在本地假图上。"""

    def __init__(self, name: str, *, model: str, caps: Capability, pricing: Pricing | None = None,
                 reason: str = "mock", note: str = "", config: dict | None = None,
                 latency_s: float = 0.02, rate: dict | None = None):
        super().__init__(model=model, pricing=pricing, timeout_s=5.0, rate=rate or {},
                         params={}, mock=True, note=note or reason, config=config or {})
        self.name = name
        self.caps = caps
        self.reason = str(reason or "mock")
        self.latency_s = max(0.0, float(latency_s))

    def available(self) -> tuple:
        return True, "mock: " + self.reason

    def generate(self, req: GenerateRequest) -> GenerateResult:
        started = time.time()
        width, height = self.caps.clamp(req.width, req.height) if not self.caps.accepts(
            req.width, req.height) else (req.width, req.height)
        n = max(1, min(int(req.n or 1), max(1, self.caps.max_n)))
        base_seed = int(req.seed) if req.seed is not None else int(time.time()) % 100000
        images = []
        for i in range(n):
            seed = base_seed + i
            label = "%s / %s" % (self.name, self.model.split("/")[-1][:26])
            out = self.out_path(req, i)
            render_mock(out, width, height, seed=seed, label=label, provider=self.name,
                        asset_class=req.asset_class)
            images.append(out)
        # 模拟一点可测的延迟，但不要拖慢 selftest
        time.sleep(self.latency_s * n)
        return self._finalize(images, req, started=started, mode="mock",
                              meta={"mock": True, "mock_reason": self.reason,
                                    "requested_size": req.size, "served_size": "%dx%d" % (width, height),
                                    "dropped": [p for p in self.supports_request(req)
                                                if p.startswith("negative")]})

    def describe(self) -> dict:
        d = super().describe()
        d.update({"mock": True, "mock_reason": self.reason})
        return d


__all__ = ["MockProvider", "render_mock"]
