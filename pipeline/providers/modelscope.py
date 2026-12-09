#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""魔搭 ModelScope API-Inference 适配器（pipeline/providers/modelscope.py）.

模式：异步（submit -> poll），正好覆盖接口要求的"同步/异步（轮询）两种"。
端点：POST {base}/v1/images/generations  （带 X-ModelScope-Async-Mode: true）
      GET  {base}/v1/tasks/{task_id}       （带 X-ModelScope-Task-Type: image_generation）
鉴权：Authorization: Bearer $MODELSCOPE_API_KEY

返回结构（两种都兼容）：{"task_id": "..."} -> {"task_status": "SUCCEED", "output_images": [...]}.
任务状态：PENDING / RUNNING / SUCCEED / FAILED；FAILED 记 server 错误（可重试），
超时记 timeout（可重试，但客户端不应无限重试）。

免费额度模型按 0 元记账（pricing.json），有并发/频率限制，所以 rate.min_interval_s=1.0。
"""
from __future__ import annotations

import time

from .base import (Capability, GenerateRequest, GenerateResult, Provider, ProviderError, Pricing)
from .remote import api_error_text, auth_headers, extract_image_refs, save_refs

SUCCESS_STATES = {"SUCCEED", "SUCCEEDED", "SUCCESS", "DONE", "COMPLETED", "FINISHED"}
FAIL_STATES = {"FAILED", "FAIL", "ERROR", "CANCELED", "CANCELLED"}


class ModelScopeProvider(Provider):
    name = "modelscope"
    caps = Capability(supports_ref_images=False, max_ref_images=0, supports_negative=True,
                      supports_transparent=False, supports_async=True, max_n=4,
                      max_side_px=1024, sizes=(),
                      notes="异步 submit+poll；免费额度（0 元/张，限速）。")

    def __init__(self, *, api_key: str, model: str, pricing: Pricing | None = None,
                 base_url: str = "https://api-inference.modelscope.cn",
                 endpoint: str = "/v1/images/generations",
                 task_endpoint: str = "/v1/tasks/{task_id}",
                 timeout_s: float = 90, poll_interval_s: float = 3.0,
                 poll_timeout_s: float = 240, rate: dict | None = None,
                 params: dict | None = None, config: dict | None = None):
        super().__init__(model=model, pricing=pricing, timeout_s=timeout_s, rate=rate,
                         params=params, note="modelscope api-inference", config=config)
        self.api_key = str(api_key or "")
        self.base_url = str(base_url).rstrip("/")
        self.endpoint = endpoint
        self.task_endpoint = task_endpoint
        self.poll_interval_s = max(0.5, float(poll_interval_s))
        self.poll_timeout_s = max(10.0, float(poll_timeout_s))

    def available(self) -> tuple:
        if not self.api_key:
            return False, "MODELSCOPE_API_KEY not set"
        return True, ""

    # -- async interface ----------------------------------------------------
    def generate(self, req: GenerateRequest) -> GenerateResult:
        handle = self.submit(req)
        return self.poll(handle, req)

    def submit(self, req: GenerateRequest) -> str:
        if not self.api_key:
            raise ProviderError("no_key", "MODELSCOPE_API_KEY not set", provider=self.name,
                                model=self.model)
        problems = [p for p in self.supports_request(req) if not p.startswith("negative")]
        if problems:
            raise ProviderError("invalid_request", "; ".join(problems), provider=self.name,
                                model=self.model)
        n = max(1, min(int(req.n or 1), self.caps.max_n))
        body = {"model": self.model, "prompt": req.prompt, "n": n, "size": req.size}
        if req.negative and self.caps.supports_negative:
            body["negative_prompt"] = req.negative
        if req.seed is not None:
            body["seed"] = int(req.seed)
        headers = auth_headers(self.api_key, {"X-ModelScope-Async-Mode": "true"})
        with self.limiter:
            payload = self.http.request_json("POST", self.base_url + self.endpoint,
                                             headers=headers, json_body=body)
        task_id = None
        if isinstance(payload, dict):
            task_id = payload.get("task_id") or (payload.get("data") or {}).get("task_id")
        if not task_id:
            err = api_error_text(payload) or str(payload)[:300]
            raise ProviderError("server", "modelscope submit returned no task_id: %s" % err,
                                provider=self.name, model=self.model, retryable=True)
        return str(task_id)

    def poll(self, handle: str, req: GenerateRequest) -> GenerateResult:
        started = time.time()
        deadline = started + self.poll_timeout_s
        url = self.base_url + self.task_endpoint.format(task_id=handle)
        headers = auth_headers(self.api_key, {"X-ModelScope-Task-Type": "image_generation"})
        last_status = "UNKNOWN"
        while time.time() < deadline:
            with self.limiter:
                payload = self.http.request_json("GET", url, headers=headers)
            status = str((payload or {}).get("task_status") or (payload or {}).get("status") or "").upper()
            last_status = status or last_status
            if status in SUCCESS_STATES:
                refs = extract_image_refs(payload)
                if not refs:
                    raise ProviderError("server", "modelscope task %s succeeded without images" % handle,
                                        provider=self.name, model=self.model, retryable=True)
                images = save_refs(self.http, refs, req, self.name,
                                   dest_fn=lambda i: self.out_path(req, i))
                return self._finalize(images, req, started=started, mode="async",
                                      meta={"task_id": handle, "task_status": status,
                                            "poll_seconds": round(time.time() - started, 2)})
            if status in FAIL_STATES:
                msg = api_error_text(payload) or str(payload)[:300]
                raise ProviderError("server", "modelscope task %s failed (%s): %s" % (
                    handle, status, msg), provider=self.name, model=self.model, retryable=True)
            time.sleep(self.poll_interval_s)
        raise ProviderError("timeout", "modelscope task %s not finished in %.0fs (last=%s)" % (
            handle, self.poll_timeout_s, last_status), provider=self.name, model=self.model,
                            retryable=False)


__all__ = ["ModelScopeProvider"]
