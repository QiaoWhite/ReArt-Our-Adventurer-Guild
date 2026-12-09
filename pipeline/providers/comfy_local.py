#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""本机 ComfyUI 适配器（pipeline/providers/comfy_local.py）.

端点：POST {base}/prompt（提交 workflow JSON）-> GET {base}/history/{prompt_id}（轮询）
      GET {base}/view?filename=..&subfolder=..&type=output（取图）
默认 base = http://127.0.0.1:8188（本机 ComfyUI，已探测 0.3.75）。
workflow 模板：providers/workflows/txt2img_sdxl.json（占位符 {{ckpt}}/{{positive}}/...）。

GPU 安全（硬约束）
  * GPU 可能正被本地怪物批次占用：本 adapter 有 paused / gate_flag 两道闸，
    registry 只有在 allow_network 且 available() 通过时才会真的提交。
  * 超时【不】调用 /interrupt：那会打断正在跑的别人的任务。超时只报 timeout，
    由上层决定下次再试。
  * 本 adapter 不支持 img2img（模板只有 txt2img）；要 img2img 请在 providers/workflows
    里加模板并在 providers.json 里改 workflow 与 supports_ref_images。
"""
from __future__ import annotations

import json
import random
import time
import uuid
from pathlib import Path

from .base import (Capability, GenerateRequest, GenerateResult, Provider, ProviderError, Pricing,
                   save_image_bytes)

HERE = Path(__file__).resolve().parent


class ComfyLocalProvider(Provider):
    name = "comfy-local"
    caps = Capability(supports_ref_images=False, max_ref_images=0, supports_negative=True,
                      supports_transparent=False, supports_async=True, max_n=4,
                      max_side_px=1536, sizes=(),
                      notes="本机 SDXL（animagine-xl-4.0）；GPU 共享，作为兜底/高质量通道。")

    def __init__(self, *, model: str, pricing: Pricing | None = None,
                 base_url: str = "http://127.0.0.1:8188",
                 workflow: str = "workflows/txt2img_sdxl.json", timeout_s: float = 60,
                 poll_interval_s: float = 1.0, poll_timeout_s: float = 900,
                 paused: bool = False, gate_flag: str | None = None,
                 rate: dict | None = None, params: dict | None = None,
                 config: dict | None = None):
        super().__init__(model=model, pricing=pricing, timeout_s=timeout_s, rate=rate,
                         params=params, note="comfyui local 8188", config=config)
        self.base_url = str(base_url).rstrip("/")
        self.workflow = str(workflow)
        self.ckpt = model or "animagine-xl-4.0.safetensors"
        self.poll_interval_s = max(0.2, float(poll_interval_s))
        self.poll_timeout_s = max(30.0, float(poll_timeout_s))
        self.paused = bool(paused)
        self.gate_flag = gate_flag
        self.client_id = "guildrepaint-" + uuid.uuid4().hex[:12]

    # -- workflow template --------------------------------------------------
    def workflow_path(self) -> Path:
        p = Path(self.workflow)
        return p if p.is_absolute() else (HERE / p)

    def _render_workflow(self, req: GenerateRequest) -> dict:
        path = self.workflow_path()
        if not path.is_file():
            raise ProviderError("config", "comfy workflow template not found: %s" % path,
                                provider=self.name, model=self.model)
        text = path.read_text(encoding="utf-8")
        n = max(1, min(int(req.n or 1), self.caps.max_n))
        seed = int(req.seed) if req.seed is not None else random.randint(0, 2 ** 31 - 1)
        values = {
            "ckpt": self.ckpt,
            "positive": req.prompt,
            "negative": req.negative or "",
            "width": int(req.width),
            "height": int(req.height),
            "seed": seed,
            "batch_size": n,
            "steps": int(self.params.get("steps", 28)),
            "cfg": float(self.params.get("cfg", 6.0)),
            "sampler": str(self.params.get("sampler", "euler_ancestral")),
            "scheduler": str(self.params.get("scheduler", "normal")),
            "prefix": "gr/" + str(req.file_stem)[:60],
        }
        for key, value in values.items():
            text = text.replace('"{{%s}}"' % key, json.dumps(value, ensure_ascii=False))
        if "{{" in text:
            raise ProviderError("config", "unfilled placeholders in workflow template: %s" % path,
                                provider=self.name, model=self.model)
        try:
            return json.loads(text)
        except Exception as exc:
            raise ProviderError("config", "workflow template is not valid JSON after render: %r" % (exc,),
                                provider=self.name, model=self.model) from None

    # -- availability -------------------------------------------------------
    def available(self) -> tuple:
        if self.paused:
            return False, "paused=true (GPU shared with local batches)"
        if self.gate_flag and not Path(self.gate_flag).is_file():
            return False, "gate flag missing: %s" % self.gate_flag
        if not self.workflow_path().is_file():
            return False, "workflow template missing: %s" % self.workflow_path()
        try:
            resp = self.http.request("GET", self.base_url + "/system_stats", timeout_s=2.5)
        except ProviderError as exc:
            return False, "comfy unreachable: %s" % exc.message
        if resp.status != 200:
            return False, "comfy health returned HTTP %d" % resp.status
        return True, ""

    # -- interface ----------------------------------------------------------
    def generate(self, req: GenerateRequest) -> GenerateResult:
        ok, reason = self.available()
        if not ok:
            raise ProviderError("unavailable", reason, provider=self.name, model=self.model)
        if req.ref_images:
            raise ProviderError("unsupported", "img2img not configured for comfy-local",
                                provider=self.name, model=self.model)
        started = time.time()
        workflow = self._render_workflow(req)
        with self.limiter:
            payload = self.http.request_json("POST", self.base_url + "/prompt",
                                             json_body={"prompt": workflow, "client_id": self.client_id})
        prompt_id = (payload or {}).get("prompt_id")
        if not prompt_id:
            raise ProviderError("server", "comfy /prompt returned no prompt_id: %s" % str(payload)[:300],
                                provider=self.name, model=self.model, retryable=True)
        deadline = time.time() + self.poll_timeout_s
        entry = None
        while time.time() < deadline:
            with self.limiter:
                hist = self.http.request_json("GET", self.base_url + "/history/" + str(prompt_id))
            entry = (hist or {}).get(str(prompt_id))
            if entry:
                status = entry.get("status") or {}
                if str(status.get("status_str", "")).lower() == "error":
                    raise ProviderError("server", "comfy prompt %s failed: %s" % (
                        prompt_id, json.dumps(status.get("messages", []), ensure_ascii=False)[:400]),
                        provider=self.name, model=self.model, retryable=True)
                break
            time.sleep(self.poll_interval_s)
        if not entry:
            raise ProviderError("timeout", "comfy prompt %s not finished in %.0fs (do NOT interrupt shared GPU)" % (
                prompt_id, self.poll_timeout_s), provider=self.name, model=self.model)
        images = self._download_outputs(entry, req)
        if not images:
            raise ProviderError("server", "comfy prompt %s produced no images" % prompt_id,
                                provider=self.name, model=self.model, retryable=True)
        return self._finalize(images, req, started=started, mode="async",
                              meta={"prompt_id": str(prompt_id), "workflow": str(self.workflow_path()),
                                    "checkpoint": self.ckpt, "poll_seconds": round(time.time() - started, 2)})

    def _download_outputs(self, entry: dict, req: GenerateRequest) -> list:
        images = []
        outputs = entry.get("outputs") or {}
        idx = 0
        for node_id, node_out in outputs.items():
            for item in (node_out.get("images") or []):
                filename = item.get("filename")
                if not filename:
                    continue
                query = {"filename": filename, "subfolder": item.get("subfolder", ""),
                         "type": item.get("type", "output")}
                from urllib.parse import urlencode
                url = self.base_url + "/view?" + urlencode(query)
                resp = self.http.request("GET", url, headers={"Accept": "image/*"})
                images.append(save_image_bytes(resp.body, self.out_path(req, idx)))
                idx += 1
        return images


__all__ = ["ComfyLocalProvider"]
