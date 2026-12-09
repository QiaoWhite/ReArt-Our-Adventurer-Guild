#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""GuildRepaint 云端生图 provider 公共层（pipeline/providers/base.py）.

本文件只做四件事，所有适配器（ark/siliconflow/modelscope/pollinations/comfy-local）
与编排层（registry/client/generate_task）都建立在它上面：

  1. 接口契约：Capability / GenerateRequest / GenerateResult / Provider。
  2. 错误分类：ProviderError（kind + retryable），BudgetExceeded 是它的子类。
  3. 可靠性原语：RetryPolicy（指数退避）、RateLimiter（并发 + 最小间隔）、HttpClient（stdlib urllib）。
  4. 记账原语：Pricing（价格假设表，带 known/assumption 标记）、原子 JSON 写入、图像落盘校验。

设计约束
  * 只用标准库 + PIL 发 HTTP / 解析；不依赖 LLM 工具。
  * 没有 key 或未显式允许联网时，一律不真调用（由 registry 决定 mock，不在本层）。
  * 每个请求都写回 cost/latency/model 三元组，账本由 cost_ledger.py 承担。

接口
  generate(prompt, negative, ref_images, size, seed, n)
    -> {images, cost, latency, model}
  同步 provider 直接实现 generate()；异步 provider 实现 submit()/poll()，
  再由 generate() 串起来（mode 字段区分 sync/async）。
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Sequence

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = Path(__file__).resolve().parent
PIPELINE_DIR = HERE.parent
ROOT = PIPELINE_DIR.parents[1]  # .../Our Adventurer Guild

SCHEMA_PREFIX = "guildrepaint.providers"
DEFAULT_TIMEOUT_S = 120.0
USER_AGENT = "GuildRepaint-providers/1.0 (offline-first pipeline)"
MAX_ERROR_BODY = 600

RETRYABLE_KINDS = frozenset({"rate_limit", "server", "network", "timeout"})
NON_RETRYABLE_KINDS = frozenset({
    "auth", "budget", "invalid_request", "unsupported", "config", "no_key", "cancelled", "unavailable",
})


# --------------------------------------------------------------------------- misc

def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_text(text: str) -> str:
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def slug(text: str, maxlen: int = 40) -> str:
    """文件名安全的 slug（保留 ASCII 字母数字与 . _ -，其余折叠成 -）。"""
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", str(text)).strip("-._")
    s = re.sub(r"-{2,}", "-", s)
    if not s:
        s = "p" + hashlib.sha256(str(text).encode("utf-8")).hexdigest()[:8]
    return s[:maxlen].strip("-._") or "p"


def parse_size(value, default: tuple = (1024, 1024)) -> tuple:
    """把 '1024x1024' / 1024 / [w,h] / {'width','height'} 统一成 (w, h)。"""
    if value is None:
        return default
    if isinstance(value, (int, float)):
        side = int(value)
        return side, side
    if isinstance(value, dict):
        if "width" in value and "height" in value:
            return int(value["width"]), int(value["height"])
        if "size" in value:
            return parse_size(value["size"], default)
        if "side" in value:
            return parse_size(value["side"], default)
        return default
    if isinstance(value, (list, tuple)) and len(value) >= 2:
        return int(value[0]), int(value[1])
    text = str(value).strip().lower()
    m = re.match(r"^([0-9]+)[ ]*[x×*][ ]*([0-9]+)$", text)
    if m:
        return int(m.group(1)), int(m.group(2))
    if re.match(r"^[0-9]+$", text):
        return parse_size(int(text), default)
    raise ProviderError("config", "cannot parse size %r (want WxH or a single int)" % (value,))


def write_json_atomic(path, obj) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)
    return path


def read_json(path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def b64_data_url(data: bytes, mime: str = "image/png") -> str:
    return "data:%s;base64,%s" % (mime, base64.b64encode(data).decode("ascii"))


def image_file_to_data_url(path, mime: str | None = None) -> str:
    p = Path(path)
    suffix = p.suffix.lower()
    mime = mime or ("image/png" if suffix == ".png" else
                    "image/jpeg" if suffix in (".jpg", ".jpeg") else "image/webp")
    return b64_data_url(p.read_bytes(), mime)


# --------------------------------------------------------------------------- errors

class ProviderError(Exception):
    """provider 层的统一异常。

    kind        auth / rate_limit / invalid_request / unsupported / server / network /
                timeout / budget / config / no_key / cancelled / unavailable / unknown
    retryable   是否值得重试（默认由 kind 推导；429/5xx/网络/超时 = True）
    """

    def __init__(self, kind: str, message: str, *, retryable: bool | None = None,
                 status: int | None = None, provider: str | None = None, model: str | None = None,
                 retry_after_s: float | None = None, detail: str | None = None):
        super().__init__(message)
        self.kind = str(kind)
        self.message = str(message)
        self.status = status
        self.provider = provider
        self.model = model
        self.retry_after_s = retry_after_s
        self.detail = detail
        if retryable is None:
            retryable = self.kind in RETRYABLE_KINDS
        self.retryable = bool(retryable)

    def to_dict(self) -> dict:
        return {"kind": self.kind, "message": self.message, "retryable": self.retryable,
                "status": self.status, "provider": self.provider, "model": self.model,
                "retry_after_s": self.retry_after_s,
                "detail": (self.detail or "")[:MAX_ERROR_BODY] or None}

    def __repr__(self) -> str:  # pragma: no cover - debug only
        return "ProviderError(%s: %s)" % (self.kind, self.message)


class BudgetExceeded(ProviderError):
    """预算闸门触发；kind 固定 budget，永不重试。"""

    def __init__(self, message: str, *, spent_cny: float = 0.0, estimate_cny: float = 0.0,
                 budget_cny: float | None = None):
        super().__init__("budget", message, retryable=False)
        self.spent_cny = float(spent_cny)
        self.estimate_cny = float(estimate_cny)
        self.budget_cny = budget_cny


# --------------------------------------------------------------------------- retry

@dataclass
class RetryPolicy:
    """指数退避 + 抖动；只重试 retryable 的错误，budget/auth 之类立即上抛。"""

    max_retries: int = 2
    base_delay_s: float = 1.5
    max_delay_s: float = 8.0
    jitter: float = 0.2
    sleep: Callable[[float], None] = time.sleep

    def delay_for(self, attempt: int, err: ProviderError | None = None) -> float:
        delay = min(self.max_delay_s, self.base_delay_s * (2 ** max(0, attempt - 1)))
        if err is not None and err.retry_after_s:
            delay = max(delay, float(err.retry_after_s))
        if self.jitter:
            seed = (attempt * 7919 + (id(err) if err is not None else 0)) % 1000
            f = 1.0 + self.jitter * (2.0 * seed / 1000.0 - 1.0)
            delay = delay * f
        return max(0.0, delay)

    def run(self, fn: Callable[[], Any], *,
            on_retry: Callable[[int, ProviderError], None] | None = None) -> Any:
        attempt = 0
        while True:
            attempt += 1
            try:
                return fn()
            except ProviderError as err:
                if not err.retryable or attempt > self.max_retries:
                    raise
                if on_retry is not None:
                    on_retry(attempt, err)
                self.sleep(self.delay_for(attempt, err))


# --------------------------------------------------------------------------- rate limit

class RateLimiter:
    """并发上限 + 最小请求间隔（跨线程共享）。"""

    def __init__(self, min_interval_s: float = 0.0, max_concurrency: int = 1):
        self.min_interval_s = max(0.0, float(min_interval_s or 0.0))
        self._sem = threading.Semaphore(max(1, int(max_concurrency or 1)))
        self._lock = threading.Lock()
        self._next_at = 0.0

    def __enter__(self):
        self._sem.acquire()
        try:
            if self.min_interval_s > 0:
                with self._lock:
                    now = time.time()
                    wait = max(0.0, self._next_at - now)
                    self._next_at = max(now, self._next_at) + self.min_interval_s
                if wait > 0:
                    time.sleep(wait)
        except BaseException:
            self._sem.release()
            raise
        return self

    def __exit__(self, exc_type, exc, tb):
        self._sem.release()
        return False


# --------------------------------------------------------------------------- http

@dataclass
class HttpResponse:
    status: int
    headers: dict
    body: bytes
    url: str

    def json(self) -> Any:
        try:
            return json.loads(self.body.decode("utf-8", errors="replace"))
        except Exception as exc:
            snippet = self.body[:MAX_ERROR_BODY].decode("utf-8", errors="replace")
            raise ProviderError("server", "response is not JSON: %r (body=%s)" % (exc, snippet),
                                status=self.status) from None

    def header(self, name: str, default=None):
        for k, v in self.headers.items():
            if k.lower() == name.lower():
                return v
        return default


class HttpClient:
    """极简 stdlib HTTP 客户端；把 HTTP 状态映射成 ProviderError。"""

    def __init__(self, timeout_s: float = DEFAULT_TIMEOUT_S, user_agent: str = USER_AGENT):
        self.timeout_s = float(timeout_s)
        self.user_agent = user_agent

    def request(self, method: str, url: str, *, headers: dict | None = None,
                json_body: Any = None, body: bytes | None = None,
                timeout_s: float | None = None) -> HttpResponse:
        if not re.match(r"^https?://", str(url)):
            raise ProviderError("invalid_request", "refusing non-http(s) URL: %s" % url)
        hdrs = {"User-Agent": self.user_agent, "Accept": "application/json, image/*, */*"}
        hdrs.update(headers or {})
        data = None
        if json_body is not None:
            data = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json; charset=utf-8")
        elif body is not None:
            data = body
        req = urllib.request.Request(url, data=data, headers=hdrs, method=str(method).upper())
        timeout = float(timeout_s if timeout_s is not None else self.timeout_s)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return HttpResponse(status=int(resp.status), headers=dict(resp.headers),
                                    body=resp.read(), url=str(resp.geturl()))
        except urllib.error.HTTPError as exc:
            raw = b""
            try:
                raw = exc.read() or b""
            except Exception:
                pass
            raise self._http_error(exc.code, raw, url, exc.headers) from None
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", exc)
            if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in str(reason).lower():
                raise ProviderError("timeout", "request timed out after %.0fs: %s" % (timeout, url),
                                    retryable=True) from None
            raise ProviderError("network", "network error: %r (%s)" % (reason, url),
                                retryable=True) from None
        except (socket.timeout, TimeoutError) as exc:
            raise ProviderError("timeout", "request timed out after %.0fs: %s (%r)" % (timeout, url, exc),
                                retryable=True) from None
        except Exception as exc:  # pragma: no cover - defensive
            raise ProviderError("network", "unexpected HTTP failure: %r (%s)" % (exc, url),
                                retryable=True) from None

    @staticmethod
    def _http_error(status: int, raw: bytes, url: str, headers) -> ProviderError:
        snippet = raw[:MAX_ERROR_BODY].decode("utf-8", errors="replace").strip()
        retry_after = None
        try:
            retry_after = float(dict(headers or {}).get("Retry-After"))
        except Exception:
            retry_after = None
        if status in (401, 403):
            kind = "auth"
        elif status == 404:
            kind = "invalid_request"
        elif status == 408:
            kind = "timeout"
        elif status == 429:
            kind = "rate_limit"
        elif 500 <= status < 600:
            kind = "server"
        else:
            kind = "invalid_request"
        return ProviderError(kind, "HTTP %d from %s: %s" % (status, url, snippet or "<empty body>"),
                             status=status, retry_after_s=retry_after)

    def request_json(self, method: str, url: str, **kwargs) -> Any:
        return self.request(method, url, **kwargs).json()

    def download_image(self, url: str, dest) -> Path:
        resp = self.request("GET", url, headers={"Accept": "image/*"})
        if resp.status >= 400:
            raise ProviderError("server", "image download failed: HTTP %d" % resp.status,
                                status=resp.status)
        return save_image_bytes(resp.body, dest)


# --------------------------------------------------------------------------- image io

def save_image_bytes(data: bytes, dest, *, expect_min_bytes: int = 64) -> Path:
    """校验 + 转存为 PNG；坏图/空图直接抛 server 错误（可重试）。"""
    from PIL import Image

    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if data is None or len(data) < expect_min_bytes:
        raise ProviderError("server", "image payload too small (%d bytes) -> %s" % (
            0 if data is None else len(data), dest), retryable=True)
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception as exc:
        raise ProviderError("server", "cannot decode provider image: %r" % (exc,),
                            retryable=True) from None
    if im.mode not in ("RGB", "RGBA", "L", "LA"):
        im = im.convert("RGBA" if "transparency" in im.info or "A" in im.getbands() else "RGB")
    tmp = dest.with_suffix(dest.suffix + ".part")
    try:
        im.save(tmp, format="PNG")
        os.replace(tmp, dest)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    return dest


def image_size(path) -> tuple:
    from PIL import Image
    with Image.open(path) as im:
        return im.size


# --------------------------------------------------------------------------- pricing

@dataclass(frozen=True)
class PriceQuote:
    cost_cny: float
    per_image_cny: float
    n: int
    known: bool
    assumption: bool
    provider: str
    model: str
    note: str = ""

    def to_dict(self) -> dict:
        return {"cost_cny": round(self.cost_cny, 6), "per_image_cny": round(self.per_image_cny, 6),
                "n": self.n, "known": self.known, "assumption": self.assumption,
                "provider": self.provider, "model": self.model, "note": self.note or None}


class Pricing:
    """价格假设表（pricing.json）。未知价格不静默按 0 处理：known=False 交给调用方决定。"""

    def __init__(self, doc: dict, path=None):
        self.doc = doc or {}
        self.path = Path(path) if path else None
        self.providers = self.doc.get("providers") or {}

    @classmethod
    def load(cls, path=None) -> "Pricing":
        p = path or os.environ.get("GUILDREPAINT_PRICING") or (HERE / "pricing.json")
        return cls(read_json(p), p)

    def models(self, provider: str) -> list:
        return sorted(((self.providers.get(provider) or {}).get("models") or {}).keys())

    def price(self, provider: str, model: str, width: int, height: int, n: int = 1) -> PriceQuote:
        prov = self.providers.get(provider) or {}
        entry = (prov.get("models") or {}).get(model)
        n = max(1, int(n or 1))
        if entry is None:
            return PriceQuote(0.0, 0.0, n, False, True, provider, model,
                              note="model %s not in pricing.json" % model)
        size_key = "%dx%d" % (int(width), int(height))
        sizes = entry.get("sizes") or {}
        per = None
        if size_key in sizes:
            per = float(sizes[size_key])
        elif entry.get("per_image") is not None:
            per = float(entry["per_image"])
        elif prov.get("default_per_image") is not None:
            per = float(prov["default_per_image"])
        if per is None:
            return PriceQuote(0.0, 0.0, n, False, True, provider, model,
                              note="no price for %s %s at %s" % (provider, model, size_key))
        return PriceQuote(round(per * n, 6), round(per, 6), n, True,
                          bool(entry.get("assumption", True)),
                          provider, model, note=entry.get("note") or "")


# --------------------------------------------------------------------------- capability

@dataclass(frozen=True)
class Capability:
    """provider 能力声明；routing 依赖它做尺寸/参考图/负向词判断。"""

    supports_ref_images: bool = False
    max_ref_images: int = 0
    supports_negative: bool = True
    supports_transparent: bool = False
    supports_async: bool = False
    max_n: int = 1
    max_side_px: int = 1024
    sizes: tuple = ()          # 显式支持的 "WxH"；空 = 任意边长 <= max_side_px
    notes: str = ""

    def accepts(self, width: int, height: int) -> bool:
        if self.sizes:
            return ("%dx%d" % (int(width), int(height))) in set(self.sizes)
        return max(int(width), int(height)) <= self.max_side_px and min(int(width), int(height)) >= 256

    def clamp(self, width: int, height: int) -> tuple:
        width, height = int(width), int(height)
        if self.accepts(width, height):
            return width, height
        if self.sizes:
            base = width * height

            def area(s):
                w, h = parse_size(s)
                return w * h

            best = min(self.sizes, key=lambda s: abs(area(s) - base))
            return parse_size(best)
        scale = self.max_side_px / float(max(1, max(width, height)))
        w = max(256, int(round(width * scale / 8.0)) * 8)
        h = max(256, int(round(height * scale / 8.0)) * 8)
        return min(w, self.max_side_px), min(h, self.max_side_px)

    def to_dict(self) -> dict:
        return {"supports_ref_images": self.supports_ref_images,
                "max_ref_images": self.max_ref_images,
                "supports_negative": self.supports_negative,
                "supports_transparent": self.supports_transparent,
                "supports_async": self.supports_async, "max_n": self.max_n,
                "max_side_px": self.max_side_px, "sizes": list(self.sizes),
                "notes": self.notes or None}


# --------------------------------------------------------------------------- request/result

@dataclass
class GenerateRequest:
    """统一请求。size 用 width/height；外部 CLI 接受 '1024x1024'。"""

    prompt: str
    negative: str = ""
    ref_images: list = field(default_factory=list)
    width: int = 1024
    height: int = 1024
    seed: int | None = None
    n: int = 1
    out_dir: str | None = None
    file_stem: str = "image"
    asset_class: str = ""
    tier: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def size(self) -> str:
        return "%dx%d" % (self.width, self.height)

    def to_dict(self) -> dict:
        return {"prompt": self.prompt, "negative": self.negative,
                "ref_images": list(self.ref_images), "size": self.size,
                "width": self.width, "height": self.height, "seed": self.seed,
                "n": self.n, "out_dir": self.out_dir, "file_stem": self.file_stem,
                "asset_class": self.asset_class, "tier": self.tier,
                "extra": dict(self.extra or {})}

    def with_changes(self, **kwargs) -> "GenerateRequest":
        return replace(self, **kwargs)


@dataclass
class GenerateResult:
    images: list
    provider: str
    model: str
    cost_cny: float = 0.0
    latency_s: float = 0.0
    mode: str = "sync"
    mock: bool = False
    meta: dict = field(default_factory=dict)

    @property
    def count(self) -> int:
        return len(self.images)

    def to_dict(self) -> dict:
        return {"images": list(self.images), "provider": self.provider, "model": self.model,
                "cost_cny": round(float(self.cost_cny), 6),
                "latency_s": round(float(self.latency_s), 3),
                "mode": self.mode, "mock": bool(self.mock), "meta": dict(self.meta or {})}


# --------------------------------------------------------------------------- provider abc

class Provider:
    """provider 基类。

    子类至少要设 name 与 caps，并实现 generate()；异步 provider 可只实现
    submit()/poll() 并用默认 generate()（submit -> poll 轮询）。
    """

    name = "provider"
    caps = Capability()

    def __init__(self, *, model: str, pricing: Pricing | None = None,
                 timeout_s: float = DEFAULT_TIMEOUT_S, rate: dict | None = None,
                 params: dict | None = None, mock: bool = False, note: str = "",
                 config: dict | None = None):
        self.model = model or ""
        self.pricing = pricing or Pricing.load()
        self.timeout_s = float(timeout_s)
        self.params = dict(params or {})
        self.mock = bool(mock)
        self.note = note or ""
        self.config = dict(config or {})
        rate = rate or {}
        self.limiter = RateLimiter(rate.get("min_interval_s", 0.0), rate.get("max_concurrency", 1))
        self.http = HttpClient(timeout_s=self.timeout_s)

    # -- capability ---------------------------------------------------------
    def available(self) -> tuple:
        """便宜的就绪判断（不产生计费、不排队 GPU）。返回 (ok, reason)。"""
        return True, ""

    def supports_request(self, req: GenerateRequest) -> list:
        """返回该请求与能力的冲突列表（空 = 无冲突）。"""
        problems = []
        if req.ref_images and not self.caps.supports_ref_images:
            problems.append("ref_images unsupported")
        if len(req.ref_images) > self.caps.max_ref_images:
            problems.append("too many ref_images (%d > %d)" % (
                len(req.ref_images), self.caps.max_ref_images))
        if req.negative and not self.caps.supports_negative:
            problems.append("negative prompt unsupported (will be dropped)")
        if not self.caps.accepts(req.width, req.height):
            problems.append("size %dx%d not in capability (%s)" % (
                req.width, req.height,
                ", ".join(self.caps.sizes) or "max_side=%d" % self.caps.max_side_px))
        return problems

    # -- pricing ------------------------------------------------------------
    def estimate_cost(self, req: GenerateRequest) -> PriceQuote:
        return self.pricing.price(self.name, self.model, req.width, req.height, req.n)

    # -- output helpers -----------------------------------------------------
    def out_path(self, req: GenerateRequest, index: int) -> Path:
        out_dir = Path(req.out_dir or (ROOT / "F-dsh-tmp" / "providers"))
        out_dir.mkdir(parents=True, exist_ok=True)
        return out_dir / ("%s-i%d.png" % (req.file_stem, index))

    def _finalize(self, images: Sequence, req: GenerateRequest, *, started: float,
                  mode: str = "sync", meta: dict | None = None) -> GenerateResult:
        quote = self.pricing.price(self.name, self.model, req.width, req.height, max(1, len(images)))
        return GenerateResult(images=[str(p) for p in images], provider=self.name,
                              model=self.model, cost_cny=quote.cost_cny,
                              latency_s=time.time() - started, mode=mode, mock=self.mock,
                              meta=dict(meta or {}, price=quote.to_dict()))

    # -- interface ----------------------------------------------------------
    def generate(self, req: GenerateRequest) -> GenerateResult:
        raise NotImplementedError

    def submit(self, req: GenerateRequest) -> str:
        raise ProviderError("unsupported", "%s does not implement async submit()" % self.name)

    def poll(self, handle: str, req: GenerateRequest) -> GenerateResult:
        raise ProviderError("unsupported", "%s does not implement async poll()" % self.name)

    def describe(self) -> dict:
        return {"name": self.name, "model": self.model, "mock": self.mock,
                "note": self.note or None, "capability": self.caps.to_dict()}


__all__ = [
    "HERE", "PIPELINE_DIR", "ROOT", "SCHEMA_PREFIX", "USER_AGENT",
    "ProviderError", "BudgetExceeded", "RETRYABLE_KINDS", "NON_RETRYABLE_KINDS",
    "RetryPolicy", "RateLimiter", "HttpClient", "HttpResponse",
    "Capability", "GenerateRequest", "GenerateResult", "Provider",
    "Pricing", "PriceQuote",
    "now_iso", "sha256_text", "slug", "parse_size", "write_json_atomic", "read_json",
    "b64_data_url", "image_file_to_data_url", "save_image_bytes", "image_size",
]
