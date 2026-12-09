#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""远端响应解析的公共小工具（pipeline/providers/remote.py）.

各家 API 的返回结构不一致（url / b64_json / output_images / data[].url ...），
这里统一抽成 refs = [("url"|"b64", value)]，再统一下载/解码落盘。
"""
from __future__ import annotations

import base64
from pathlib import Path

from .base import ProviderError, HttpClient, save_image_bytes


def auth_headers(api_key: str, extra: dict | None = None) -> dict:
    if not api_key:
        raise ProviderError("no_key", "api key is empty (check env var)", retryable=False)
    h = {"Authorization": "Bearer %s" % api_key}
    h.update(extra or {})
    return h


def extract_image_refs(payload) -> list:
    """从常见返回结构里抽图片引用；抽不到返回空列表（由调用方决定报错）。"""
    refs = []

    def add(item):
        if isinstance(item, str):
            if item.startswith("data:"):
                refs.append(("b64", item.split(",", 1)[1]))
            elif item.startswith("http"):
                refs.append(("url", item))
            return
        if isinstance(item, dict):
            for k in ("url", "image_url", "image", "output"):
                v = item.get(k)
                if isinstance(v, str) and v:
                    if v.startswith("data:"):
                        refs.append(("b64", v.split(",", 1)[1]))
                    else:
                        refs.append(("url", v))
                    return
            for k in ("b64_json", "base64", "image_base64"):
                v = item.get(k)
                if isinstance(v, str) and v:
                    refs.append(("b64", v))
                    return

    if isinstance(payload, list):
        for item in payload:
            add(item)
        return refs
    if not isinstance(payload, dict):
        return refs
    for key in ("data", "images", "output_images", "outputs", "artifacts"):
        v = payload.get(key)
        if isinstance(v, list):
            for item in v:
                add(item)
        elif isinstance(v, (str, dict)):
            add(v)
    if not refs:
        nested = payload.get("result") or payload.get("output")
        if isinstance(nested, dict):
            for key in ("images", "data", "output_images", "urls"):
                v = nested.get(key)
                if isinstance(v, list):
                    for item in v:
                        add(item)
    return refs


def api_error_text(payload) -> str:
    """把 {error:{message}} / {message} / {code,message} 之类压成一行。"""
    if isinstance(payload, dict):
        for key in ("error", "error_msg", "message", "msg", "detail"):
            v = payload.get(key)
            if isinstance(v, dict):
                inner = v.get("message") or v.get("msg") or v.get("code")
                if inner:
                    return str(inner)
            elif isinstance(v, str) and v:
                return v
        code = payload.get("code")
        if code not in (None, 0, "0", "OK", "ok"):
            return "code=%s" % code
    return ""


def save_refs(http: HttpClient, refs: list, req, provider: str, *, max_images: int | None = None,
              dest_fn=None) -> list:
    """把 refs 落成 PNG，返回路径列表；dest_fn(idx) 决定落盘路径。"""
    if not refs:
        raise ProviderError("server", "%s returned no image references" % provider, retryable=True)
    limit = max_images or len(refs)
    paths = []
    for idx, (kind, value) in enumerate(refs[:limit]):
        dest = dest_fn(idx) if dest_fn is not None else _dest_for(req, idx, provider)
        if kind == "b64":
            try:
                data = base64.b64decode(value)
            except Exception as exc:
                raise ProviderError("server", "cannot base64-decode image: %r" % (exc,),
                                    retryable=True) from None
            paths.append(save_image_bytes(data, dest))
        else:
            paths.append(http.download_image(value, dest))
    return paths


def _dest_for(req, idx: int, provider: str) -> Path:
    out_dir = Path(req.out_dir or ".")
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir / ("%s-i%d.png" % (req.file_stem, idx))


__all__ = ["auth_headers", "extract_image_refs", "api_error_text", "save_refs"]
