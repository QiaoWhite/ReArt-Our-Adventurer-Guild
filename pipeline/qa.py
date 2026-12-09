#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""GuildRepaint 机械验收（pipeline/qa.py）.

职责
  * 输入：stage 名、图像目录/文件、参考目录/文件（可选）、stage 报告 JSON（可选）。
  * 计算：配准位移/置信度、NCC（边缘/灰度）、MAD、alpha IoU、edge energy、64px 可读性代理。
  * 判定：阈值来自 pipeline/thresholds.json，可按 stage 与 batch override 覆盖。
  * 产物：metrics.json + contact_sheet.png + exceptions.json；任一失败写 exceptions.json。

用法
  python pipeline/qa.py --stage split_recompose --out F:/dsh-tmp/pipeline/qa/x \
      --images F:/.../recompose_2048.png --ref F:/.../whole.png \
      --stage-report F:/.../split-report.json

  python pipeline/qa.py --stage monster_candidate --out ... \
      --images F:/dsh-tmp/monster-v2/cand --ref F:/dsh-tmp/monster-v2/src \
      --image-strip "-[a-z]$" --ref-suffix _rgba

退出码：0 = 通过/仅警告（screen 模式恒 0）；2 = 有失败；1 = 运行错误。
"""
from __future__ import annotations

import argparse
import fnmatch
import glob
import hashlib
import json
import math
import os
import re
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import numpy as np
from PIL import Image, ImageDraw, ImageFont

try:
    from scipy.ndimage import sobel as _sobel
except Exception:  # pragma: no cover - numpy fallback
    _sobel = None

QA_VERSION = "1.0.0"
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff")
HERE = Path(__file__).resolve().parent
DEFAULT_THRESHOLDS = HERE / "thresholds.json"


# --------------------------------------------------------------------------- io

def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_file(path: Path, limit_mb: int = 256) -> dict:
    """Hash a file for reproducibility; skip oversized payloads but record size."""
    path = Path(path)
    try:
        size = path.stat().st_size
    except OSError:
        return {"path": str(path), "exists": False}
    rec = {"path": str(path), "bytes": size, "exists": True}
    if size <= limit_mb * 1024 * 1024:
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        rec["sha256"] = h.hexdigest()
    else:
        rec["sha256"] = None
        rec["hash_skipped"] = "size>%dMB" % limit_mb
    return rec


def read_json(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: Path, obj) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


# ------------------------------------------------------------------ image basics

def load_rgba(path) -> np.ndarray:
    im = Image.open(path)
    return np.asarray(im.convert("RGBA"), dtype=np.uint8)


def to_gray(rgba: np.ndarray) -> np.ndarray:
    rgb = rgba[..., :3].astype(np.float32)
    return (0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]) / 255.0


def edge_map(gray: np.ndarray) -> np.ndarray:
    if _sobel is not None:
        return np.hypot(_sobel(gray, 0), _sobel(gray, 1))
    gy, gx = np.gradient(gray)
    return np.hypot(gx, gy)


def ncc(a: np.ndarray, b: np.ndarray, mask=None) -> float:
    if a.size == 0 or b.size == 0:
        return 0.0
    if mask is not None:
        a = a[mask]
        b = b[mask]
        if a.size == 0:
            return 0.0
    a = a.astype(np.float64) - float(a.mean())
    b = b.astype(np.float64) - float(b.mean())
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float((a * b).sum() / denom) if denom > 1e-12 else 0.0


def apply_shift(arr: np.ndarray, dx: int, dy: int) -> np.ndarray:
    """Shift content by integer (dx, dy), zero-filling exposed borders."""
    out = np.zeros_like(arr)
    h, w = arr.shape[:2]
    ys0, ys1 = max(0, dy), min(h, h + dy)
    yd0, yd1 = max(0, -dy), min(h, h - dy)
    xs0, xs1 = max(0, dx), min(w, w + dx)
    xd0, xd1 = max(0, -dx), min(w, w - dx)
    if ys1 > ys0 and xs1 > xs0:
        out[yd0:yd1, xd0:xd1] = arr[ys0:ys1, xs0:xs1]
    return out


def phase_shift(edge_a: np.ndarray, edge_b: np.ndarray, max_px: int = 96):
    """Estimate integer shift of A relative to B via phase correlation on edges."""
    h, w = edge_a.shape[:2]
    win = np.outer(np.hanning(h), np.hanning(w)).astype(np.float32)
    A = np.fft.rfft2(edge_a * win)
    B = np.fft.rfft2(edge_b * win)
    R = A * np.conj(B)
    mag = np.abs(R)
    R /= (mag + 1e-8)
    corr = np.fft.irfft2(R, s=(h, w))
    iy, ix = np.unravel_index(int(np.argmax(corr)), corr.shape)
    dy = iy if iy <= h // 2 else iy - h
    dx = ix if ix <= w // 2 else ix - w
    if abs(dx) > max_px or abs(dy) > max_px:
        # wrap-around artifacts: restrict the search to a sane window
        corr2 = corr.copy()
        yy = np.fft.fftfreq(h) * h
        xx = np.fft.fftfreq(w) * w
        mask = (np.abs(yy)[:, None] > max_px) | (np.abs(xx)[None, :] > max_px)
        corr2[mask] = -1e9
        iy, ix = np.unravel_index(int(np.argmax(corr2)), corr2.shape)
        dy = iy if iy <= h // 2 else iy - h
        dx = ix if ix <= w // 2 else ix - w
    return int(dx), int(dy), float(corr.max())


def _iou_shift(ca_bool: np.ndarray, ra_bool: np.ndarray, dx: int, dy: int) -> float:
    h, w = ra_bool.shape
    shifted = apply_shift(ca_bool, dx, dy)
    inter = int((shifted & ra_bool).sum())
    union = int((shifted | ra_bool).sum())
    return inter / union if union else 0.0


def alpha_registration(ca: np.ndarray, ra: np.ndarray, max_shift: int = 24, coarse: int = 4):
    """Integer translation search maximizing alpha-mask IoU (coarse-to-fine).

    Returns (dx, dy, best_iou). Positive dx/dy means the candidate must be moved
    by (dx, dy) to land on the reference (same convention as apply_shift).
    """
    cb = ca > 0.5
    rb = ra > 0.5
    if not cb.any() or not rb.any():
        return 0, 0, 0.0
    # coarse search on reduced masks
    ch, cw = max(1, cb.shape[0] // coarse), max(1, cb.shape[1] // coarse)
    c_small = np.asarray(Image.fromarray(cb.astype(np.uint8) * 255).resize((cw, ch), Image.NEAREST)) > 127
    r_small = np.asarray(Image.fromarray(rb.astype(np.uint8) * 255).resize((cw, ch), Image.NEAREST)) > 127
    span = max(1, int(round(max_shift / coarse)))
    best = (0, 0, 0.0)
    for dy in range(-span, span + 1):
        for dx in range(-span, span + 1):
            v = _iou_shift(c_small, r_small, dx, dy)
            if v > best[2] + 1e-9:
                best = (dx, dy, v)
    # fine search (full resolution) around the coarse best
    cx, cy = best[0] * coarse, best[1] * coarse
    best_full = (0, 0, 0.0)
    for dy in range(cy - coarse, cy + coarse + 1):
        for dx in range(cx - coarse, cx + coarse + 1):
            v = _iou_shift(cb, rb, dx, dy)
            if v > best_full[2] + 1e-9:
                best_full = (dx, dy, v)
    if best_full[2] == 0.0:  # fall back to centroid delta
        ys, xs = np.where(cb)
        ys2, xs2 = np.where(rb)
        return int(round(xs2.mean() - xs.mean())), int(round(ys2.mean() - ys.mean())), 0.0
    return best_full


def _thumb64(rgb: np.ndarray, alpha: np.ndarray, bbox=None) -> np.ndarray:
    im = Image.fromarray(np.dstack([rgb, np.clip(alpha * 255, 0, 255).astype(np.uint8)]), "RGBA")
    if bbox is not None:
        im = im.crop(bbox)
    im.thumbnail((64, 64), Image.LANCZOS)
    bg = Image.new("RGBA", im.size, (128, 128, 128, 255))
    bg.alpha_composite(im)
    return np.asarray(bg.convert("L"), dtype=np.float32) / 255.0


# ------------------------------------------------------------------ metrics core

def image_metrics(path: str) -> dict:
    """Absolute (no reference) metrics for a single image."""
    rgba = load_rgba(path)
    gray = to_gray(rgba)
    alpha = rgba[..., 3].astype(np.float32) / 255.0
    edge = edge_map(gray)
    rgb = rgba[..., :3].astype(np.float32) / 255.0
    mx = rgb.max(axis=2)
    mn = rgb.min(axis=2)
    sat = np.zeros_like(mx)
    nz = mx > 1e-6
    sat[nz] = (mx[nz] - mn[nz]) / mx[nz]
    # warm hue fraction (0-60 or 330-360)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    d = mx - mn + 1e-8
    h = np.zeros_like(mx)
    m = mx == r
    h[m] = ((g - b) / d)[m] % 6
    m = (mx == g) & (mx != r)
    h[m] = ((b - r) / d + 2)[m]
    m = (mx == b) & (mx != r) & (mx != g)
    h[m] = ((r - g) / d + 4)[m]
    h *= 60.0
    warm = ((h <= 60) | (h >= 330)) & (sat > 0.08)
    cool = (h >= 180) & (h <= 270) & (sat > 0.08)
    t = _thumb64(rgba[..., :3], alpha)
    return {
        "width": int(rgba.shape[1]),
        "height": int(rgba.shape[0]),
        "edge_energy": round(float(edge.mean()), 6),
        "luma_std": round(float(gray.std()), 6),
        "alpha_coverage": round(float((alpha > 0.5).mean()), 6),
        "readable64_lstd": round(float(t.std()), 6),
        "palette_S": round(float(sat.mean()), 6),
        "palette_V": round(float(mx.mean()), 6),
        "warm_frac": round(float(warm.mean()), 6),
        "cool_frac": round(float(cool.mean()), 6),
    }


def compute_pair(image_path: str, ref_path: str, name: str = "", strip_removed: str = "") -> dict:
    """Metrics of image vs reference. Candidate is resized to the reference canvas."""
    ci = Image.open(image_path)
    ri = Image.open(ref_path)
    size_mismatch = 0
    if ci.size != ri.size:
        size_mismatch = 1
        ci = ci.resize(ri.size, Image.LANCZOS)
    c = np.asarray(ci.convert("RGBA"), dtype=np.uint8)
    r = np.asarray(ri.convert("RGBA"), dtype=np.uint8)
    ca = c[..., 3].astype(np.float32) / 255.0
    ra = r[..., 3].astype(np.float32) / 255.0
    cg = to_gray(c)
    rg = to_gray(r)
    coverage_c = float((ca > 0.05).mean())
    coverage_r = float((ra > 0.05).mean())
    sprite = coverage_r < 0.995 and coverage_c < 0.995 and coverage_r > 0.002

    t0 = time.time()
    if sprite:
        dx, dy, peak = alpha_registration(ca, ra, max_shift=24)
        registration = "alpha_mask"
        alpha_iou_delivered = _iou_shift(ca > 0.5, ra > 0.5, 0, 0)
    else:
        dx, dy, peak = phase_shift(edge_map(cg), edge_map(rg))
        registration = "phase_edge"
        alpha_iou_delivered = None

    c2 = apply_shift(c, dx, dy)
    ca2 = apply_shift(ca, dx, dy)
    cg2 = apply_shift(cg, dx, dy)
    em = edge_map(cg2)
    en = edge_map(rg)
    ncc_edge = ncc(em, en)
    ncc_gray = ncc(cg2, rg)

    diff = np.abs(c2[..., :3].astype(np.float32) - r[..., :3].astype(np.float32))
    if sprite:
        vis = (ra > 0.03) & (ca2 > 0.03)
        mad = float(diff[vis].mean()) if vis.any() else None
    else:
        mad = float(diff.mean())
    mad_all = float(diff.mean())

    ee_c = float(em.mean())
    ee_r = float(en.mean())
    ee_ratio = ee_c / ee_r if ee_r > 1e-9 else None

    bbox = None
    alpha_iou = alpha_iou_delivered
    if sprite:
        alpha_iou = _iou_shift(ca2 > 0.5, ra > 0.5, 0, 0)
        ys, xs = np.where(ra > 0.05)
        if len(xs):
            pad = 8
            bbox = (max(0, int(xs.min()) - pad), max(0, int(ys.min()) - pad),
                    min(c.shape[1], int(xs.max()) + pad), min(c.shape[0], int(ys.max()) + pad))
    tc = _thumb64(c2[..., :3], ca2, bbox)
    tr = _thumb64(r[..., :3], ra, bbox)
    if tc.shape != tr.shape:
        tc = np.asarray(Image.fromarray((tc * 255).astype(np.uint8)).resize(
            (tr.shape[1], tr.shape[0]), Image.LANCZOS), dtype=np.float32) / 255.0
    readable64_ncc = ncc(tc, tr)
    readable64_lstd = float(tc.std())

    return {
        "name": name,
        "image": str(image_path),
        "ref": str(ref_path),
        "image_size": [int(ci.size[0]), int(ci.size[1])],
        "ref_size": [int(ri.size[0]), int(ri.size[1])],
        "size_mismatch": size_mismatch,
        "registration": registration,
        "registration_dx": int(dx),
        "registration_dy": int(dy),
        "registration_px": int(max(abs(dx), abs(dy))),
        "registration_peak": round(float(peak), 6),
        "ncc_edge": round(float(ncc_edge), 6),
        "ncc_gray": round(float(ncc_gray), 6),
        "mad": None if mad is None else round(float(mad), 6),
        "mad_all": round(mad_all, 6),
        "alpha_iou": None if alpha_iou is None else round(float(alpha_iou), 6),
        "alpha_coverage": round(coverage_c, 6),
        "edge_energy_ratio": None if ee_ratio is None else round(float(ee_ratio), 6),
        "edge_energy": round(ee_c, 6),
        "ref_edge_energy": round(ee_r, 6),
        "readable64_ncc": round(float(readable64_ncc), 6),
        "readable64_lstd": round(readable64_lstd, 6),
        "strip_removed": strip_removed,
        "seconds": round(time.time() - t0, 3),
    }


# ------------------------------------------------------------------ thresholds

def deep_merge(base: dict, extra: dict) -> dict:
    if not isinstance(base, dict):
        base = {}
    if not isinstance(extra, dict):
        return base
    out = dict(base)
    for k, v in extra.items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


SECTIONS = ("metrics", "image_metrics", "aggregate", "stage_report", "min_pairs", "max_register_px")


def compose_thresholds(doc: dict, stage: str, override: dict | None = None) -> dict:
    """defaults -> doc.stages[stage] -> override -> override.stages[stage]."""
    out = {"version": doc.get("version", 1), "stage": stage, "sections": {}}
    merged = {k: doc.get(k, {}) for k in SECTIONS}
    merged["min_pairs"] = doc.get("min_pairs", 1)
    staged = (doc.get("stages") or {}).get(stage) or {}
    for k in SECTIONS:
        if k in staged:
            if isinstance(staged[k], dict):
                merged[k] = deep_merge(merged.get(k) or {}, staged[k])
            else:
                merged[k] = staged[k]
    if override:
        for k in SECTIONS:
            if k in override:
                if isinstance(override[k], dict):
                    merged[k] = deep_merge(merged.get(k) or {}, override[k])
                else:
                    merged[k] = override[k]
        so = (override.get("stages") or {}).get(stage) or {}
        for k in SECTIONS:
            if k in so:
                if isinstance(so[k], dict):
                    merged[k] = deep_merge(merged.get(k) or {}, so[k])
                else:
                    merged[k] = so[k]
    out["sections"] = merged
    out["raw"] = {"defaults": {k: doc.get(k) for k in SECTIONS if k in doc},
                  "stage": staged, "override": override or {}}
    return out


def _cmp_value(value, rule):
    """Return None if rule can't be applied, else list of failure strings."""
    if rule is None or not isinstance(rule, dict):
        return None if rule is None else ["bad_rule"]
    if rule.get("skip"):
        return None
    if value is None:
        return ["missing"]
    fails = []
    if isinstance(value, (list, tuple)):
        if "max_abs" in rule and value:
            value = max(abs(float(v)) for v in value)
        else:
            return ["unsupported_list_metric"]
    try:
        v = float(value)
    except (TypeError, ValueError):
        if "equal" in rule:
            return [] if bool(value) == bool(rule["equal"]) else ["equal"]
        if "equals" in rule:
            return [] if value == rule["equals"] else ["equals"]
        return ["non_numeric"]
    if rule.get("min") is not None and v < float(rule["min"]) - 1e-9:
        fails.append("min")
    if rule.get("max") is not None and v > float(rule["max"]) + 1e-9:
        fails.append("max")
    if "equal" in rule:
        try:
            if abs(v - float(rule["equal"])) > 1e-9:
                fails.append("equal")
        except (TypeError, ValueError):
            pass
    if "equals" in rule and value != rule["equals"]:
        fails.append("equals")
    return fails


def flatten(obj, prefix: str = "") -> dict:
    out = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, (dict, list)):
                out.update(flatten(v, key))
            elif isinstance(v, (int, float, bool, str)) or v is None:
                out[key] = v
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            key = f"{prefix}.{i}" if prefix else str(i)
            if isinstance(v, (dict, list)):
                out.update(flatten(v, key))
            elif isinstance(v, (int, float, bool, str)) or v is None:
                out[key] = v
    return out


# ------------------------------------------------------------------ pairing

def collect_files(specs) -> list[Path]:
    files = []
    for spec in specs or []:
        s = str(spec)
        matches = glob.glob(s, recursive=True)
        if not matches:
            matches = [s]
        for m in matches:
            p = Path(m)
            if p.is_dir():
                for ext in IMAGE_EXTS:
                    files.extend(sorted(p.rglob("*" + ext)))
                    files.extend(sorted(p.rglob("*" + ext.upper())))
            elif p.is_file():
                files.append(p)
    seen, out = set(), []
    for p in sorted(files, key=lambda q: str(q).lower()):
        key = str(p.resolve()).lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(p)
    return out


def _ref_candidates(stem: str, ref_dir: Path, ref_suffix: str, exts):
    names = []
    if ref_suffix:
        names.append(stem + ref_suffix)
    names.append(stem)
    if stem.endswith("_raw"):
        names.append(stem[:-4])
    out = []
    for base in names:
        for ext in exts:
            p = ref_dir / (base + ext)
            if p.is_file():
                out.append(p)
    return out


def _image_roots(specs) -> list[Path]:
    roots = []
    for spec in specs or []:
        s = str(spec)
        if any(ch in s for ch in "*?["):
            pre = re.split(r"[*?\[]", s, 1)[0]
            root = Path(pre)
            if not root.is_dir():
                root = root.parent
        else:
            p = Path(s)
            root = p if p.is_dir() else p.parent
        try:
            roots.append(root.resolve())
        except Exception:
            roots.append(root)
    return roots


def _name_parts(p: Path, roots: list[Path]):
    best = None
    for root in roots:
        try:
            rel = p.resolve().relative_to(root)
            if best is None or len(root.parts) > len(best[0].parts):
                best = (root, rel)
        except Exception:
            continue
    if best is None:
        return p.stem, ""
    rel = best[1]
    parent = "" if str(rel.parent) in ("", ".") else rel.parent.as_posix()
    return rel.stem, parent


def build_pairs(args):
    pairs = []
    if args.pairs_file:
        data = read_json(args.pairs_file)
        items = data.get("pairs", data) if isinstance(data, dict) else data
        for i, item in enumerate(items):
            image = Path(item["image"])
            ref = Path(item["ref"]) if item.get("ref") else None
            pairs.append({"name": item.get("name") or image.stem, "image": image, "ref": ref})
        return pairs
    images = collect_files(args.images)
    if not images:
        raise SystemExit("no images matched: %r" % (args.images,))
    if not args.ref:
        return [{"name": p.stem, "image": p, "ref": None} for p in images]
    ref_specs = collect_files([args.ref])
    # if --ref points at one file, use it for every image
    single_ref = ref_specs[0] if len(ref_specs) == 1 and Path(args.ref).is_file() else None
    strip = re.compile(args.image_strip) if args.image_strip else None
    roots = _image_roots(args.images)
    missing = []
    for p in images:
        stem_raw, parent_name = _name_parts(p, roots)
        stem = strip.sub("", stem_raw) if strip else stem_raw
        display = (parent_name + "/" + stem) if parent_name else stem
        if single_ref is not None:
            pairs.append({"name": display, "image": p, "ref": single_ref,
                          "strip_removed": stem_raw != stem})
            continue
        cands = _ref_candidates(stem, Path(args.ref), args.ref_suffix, (p.suffix.lower(), *IMAGE_EXTS))
        if not cands and stem_raw != stem:
            cands = _ref_candidates(stem_raw, Path(args.ref), args.ref_suffix, IMAGE_EXTS)
        if not cands:
            # nested layout: cand/<unit>/<pose>-a.png  <->  src/<unit>/<pose>_rgba.png
            nested = Path(args.ref) / p.parent.name
            cands = _ref_candidates(stem, nested, args.ref_suffix, (p.suffix.lower(), *IMAGE_EXTS))
            if not cands and stem_raw != stem:
                cands = _ref_candidates(stem_raw, nested, args.ref_suffix, IMAGE_EXTS)
        if cands:
            pairs.append({"name": display, "image": p, "ref": cands[0], "strip_removed": stem_raw != stem})
        else:
            missing.append(str(p))
    if missing:
        raise SystemExit("missing reference for %d image(s): %s" % (len(missing), "; ".join(missing[:8])))
    return pairs


# ------------------------------------------------------------------ evaluation

def evaluate(pairs: list[dict], image_only: list[dict], stage_reports: list[dict], thresholds: dict):
    sec = thresholds["sections"]
    fails, warns = [], []
    per_rule = sec.get("metrics") or {}
    for pair in pairs:
        for metric, rule in per_rule.items():
            value = pair.get(metric)
            res = _cmp_value(value, rule)
            if res is None:
                continue
            if res == []:
                continue
            if "missing" in res or "non_numeric" in res:
                if rule.get("optional"):
                    warns.append({"kind": "metric_unavailable", "metric": metric, "pair": pair["name"],
                                  "detail": "metric not available and rule is optional"})
                elif rule.get("warn_only"):
                    warns.append({"kind": "metric_warn", "metric": metric, "pair": pair["name"],
                                  "value": value, "threshold": rule, "detail": "metric not available"})
                else:
                    fails.append({"kind": "metric_unavailable", "metric": metric, "pair": pair["name"],
                                  "value": value, "threshold": rule,
                                  "detail": "metric not available for this pair"})
                continue
            item = {"kind": "metric", "metric": metric, "pair": pair["name"], "value": value,
                    "threshold": rule, "detail": ",".join(res)}
            (warns if rule.get("warn_only") else fails).append(item)
    for metric, rule in (sec.get("image_metrics") or {}).items():
        for rec in image_only:
            value = rec.get(metric)
            res = _cmp_value(value, rule)
            if res is None or res == []:
                continue
            if "missing" in res or "non_numeric" in res:
                if not rule.get("optional"):
                    fails.append({"kind": "image_metric_unavailable", "metric": metric, "pair": rec.get("name"),
                                  "value": value, "threshold": rule, "detail": "metric not available"})
                continue
            fails.append({"kind": "image_metric", "metric": metric, "pair": rec.get("name"), "value": value,
                          "threshold": rule, "detail": ",".join(res)})

    # aggregates (mean across pairs)
    agg_rules = sec.get("aggregate") or {}
    aggregates = {}
    for metric in agg_rules:
        vals = [p.get(metric) for p in pairs if isinstance(p.get(metric), (int, float))]
        if vals:
            aggregates[metric] = {"mean": round(float(np.mean(vals)), 6), "min": round(float(np.min(vals)), 6),
                                  "max": round(float(np.max(vals)), 6), "n": len(vals)}
        else:
            aggregates[metric] = {"mean": None, "n": 0}
    for metric, rule in agg_rules.items():
        agg = aggregates.get(metric) or {}
        mean = agg.get("mean")
        if mean is None:
            if not rule.get("optional"):
                fails.append({"kind": "aggregate_unavailable", "metric": metric, "value": None,
                              "threshold": rule, "detail": "no values"})
            continue
        if "min_mean" in rule or "max_mean" in rule:
            effective = {}
            if "min_mean" in rule:
                effective["min"] = rule["min_mean"]
            if "max_mean" in rule:
                effective["max"] = rule["max_mean"]
        else:
            effective = rule
        res = _cmp_value(mean, effective)
        if res:
            fails.append({"kind": "aggregate", "metric": metric, "value": mean, "threshold": rule,
                          "detail": ",".join(res)})

    # stage reports
    sr_rules = sec.get("stage_report") or {}
    stage_report_records = []
    flats = []
    for rep in stage_reports:
        flat = flatten(rep.get("data", rep), "")
        flats.append((rep, flat))
        stage_report_records.append({"file": rep.get("file"), "sha256": rep.get("sha256"), "keys": len(flat)})
    for pattern, rule in sr_rules.items():
        if rule.get("skip"):
            continue
        file_filter = rule.get("match_file")
        scope = [(rep, flat) for rep, flat in flats
                 if not file_filter or fnmatch.fnmatchcase(Path(str(rep.get("file"))).name, file_filter)
                 or fnmatch.fnmatchcase(str(rep.get("file")), file_filter)]
        if not scope:
            if not rule.get("optional"):
                fails.append({"kind": "stage_report_missing", "metric": pattern,
                              "threshold": rule, "detail": "no stage report matched match_file=%r" % file_filter})
            continue
        for rep, flat in scope:
            keys = [k for k in flat if fnmatch.fnmatchcase(k, pattern)]
            if not keys:
                if rule.get("optional"):
                    warns.append({"kind": "stage_metric_missing", "metric": pattern, "file": rep.get("file"),
                                  "detail": "pattern matched no keys (optional)"})
                else:
                    fails.append({"kind": "stage_metric_missing", "metric": pattern, "file": rep.get("file"),
                                  "threshold": rule, "detail": "pattern matched no keys"})
                continue
            for key in keys:
                value = flat[key]
                res = _cmp_value(value, rule)
                if res is None or res == []:
                    continue
                fails.append({"kind": "stage_metric", "metric": key, "file": rep.get("file"), "value": value,
                              "threshold": rule, "detail": ",".join(res)})
    # reports may carry their own exception lists
    for rep, raw in flats:
        if isinstance(raw, dict):
            for key in ("exceptions", "errors", "failures"):
                entries = raw.get(key)
                if isinstance(entries, list):
                    for e in entries:
                        sev = str(e.get("severity", "warning")).lower() if isinstance(e, dict) else "warning"
                        item = {"kind": "stage_exception", "file": rep.get("file"), "detail": e}
                        (fails if sev in ("fail", "error", "fatal") else warns).append(item)

    min_pairs = sec.get("min_pairs")
    if min_pairs and len(pairs) < int(min_pairs):
        fails.append({"kind": "min_pairs", "value": len(pairs), "threshold": {"min": min_pairs},
                      "detail": "not enough image pairs"})
    return fails, warns, aggregates, stage_report_records


# ------------------------------------------------------------------ contact sheet

def _font(size: int, bold: bool = False):
    candidates = [r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc",
                  r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
                  "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else
                  "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    for p in candidates:
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _fit(im: Image.Image, w: int, h: int) -> Image.Image:
    im = im.copy()
    im.thumbnail((w, h), Image.LANCZOS)
    return im


def _paste_center(board, im, x, y, w, h):
    off = (x + (w - im.width) // 2, y + (h - im.height) // 2)
    if im.mode == "RGBA":
        board.paste(im, off, im)
    else:
        board.paste(im, off)


def _label(board, xy, text, fill=(230, 230, 235), size=16, bold=False):
    ImageDraw.Draw(board).text(xy, str(text), fill=fill, font=_font(size, bold))


def build_contact_sheet(pairs, failures, warns, stage, verdict, out_path: Path, contacts, artifacts, title=""):
    W = 1560
    margin = 24
    head_h = 150
    row_h = 300
    rows = len(pairs)
    grid_title_h = 40 if artifacts else 0
    grid_rows = (len(artifacts) + 3) // 4 if artifacts else 0
    grid_h = grid_title_h + grid_rows * 210 if artifacts else 0
    H = head_h + rows * row_h + grid_h + 60
    board = Image.new("RGB", (W, max(320, H)), (22, 23, 27))
    d = ImageDraw.Draw(board)
    header = title or ("%s · mechanical QA" % stage)
    _label(board, (margin, 18), header, (255, 226, 150), 24, True)
    if verdict == "PASS":
        color = (110, 220, 140)
    elif verdict in ("WARN", "SCREEN"):
        color = (240, 200, 100)
    else:
        color = (255, 110, 110)
    box_text = "SCREEN (advisory)" if verdict == "SCREEN" else verdict
    d.rectangle([W - 300, 16, W - margin, 58], fill=color)
    _label(board, (W - 285, 26), box_text, (20, 20, 20), 20, True)
    info = "stage=%s   pairs=%d   failures=%d   warnings=%d   generated=%s" % (
        stage, len(pairs), len(failures), len(warns), now_iso())
    _label(board, (margin, 58), info, (180, 185, 195), 16)
    fail_hint = "; ".join("%s/%s=%s" % (f.get("pair", "?"), f.get("metric", "?"), f.get("value")) for f in failures[:5])
    if fail_hint:
        _label(board, (margin, 84), "FAIL: " + fail_hint[:180], (255, 160, 150), 16)
    elif warns:
        _label(board, (margin, 84), "WARN: " + str(warns[0])[:170], (230, 200, 120), 16)
    y = head_h
    for pair in pairs[:rows]:
        line1 = "ncc_edge=%s  mad=%s  reg=%spx" % (
            pair.get("ncc_edge"), pair.get("mad"), pair.get("registration_px"))
        line2 = "peak=%s  aIoU=%s  ee=%s  r64=%s" % (
            pair.get("registration_peak"), pair.get("alpha_iou"), pair.get("edge_energy_ratio"),
            pair.get("readable64_ncc"))
        _label(board, (margin, y + 6), pair.get("name", ""), (255, 255, 255), 18, True)
        _label(board, (margin, y + 30), line1, (160, 170, 185), 12)
        _label(board, (margin, y + 46), line2, (160, 170, 185), 12)
        pair_fails = [f for f in failures if f.get("pair") == pair.get("name")]
        if pair_fails:
            _label(board, (margin, y + 64), "FAIL: " + ", ".join(
                "%s=%s" % (f.get("metric"), str(f.get("value"))[:8]) for f in pair_fails[:3]),
                   (255, 140, 130), 11)
        elif [f for f in failures if not f.get("pair")]:
            _label(board, (margin, y + 64), "stage/aggregate failure", (255, 160, 150), 12)
        px = 392
        pw, ph = 365, 250
        cell_specs = [("candidate", pair.get("image")), ("reference", pair.get("ref"))]
        for i, (label, path) in enumerate(cell_specs):
            x = margin + px + i * (pw + 16)
            d.rectangle([x, y + 10, x + pw, y + 10 + ph], outline=(70, 72, 80))
            if path and Path(path).is_file():
                im = Image.open(path).convert("RGBA")
                bg = Image.new("RGBA", im.size, (128, 128, 128, 255))
                bg.alpha_composite(im)
                _paste_center(board, _fit(bg.convert("RGB"), pw - 8, ph - 28), x + 4, y + 14, pw - 8, ph - 28)
            _label(board, (x + 6, y + ph - 22), label, (200, 205, 215), 13)
        # diff panel
        x = margin + px + 2 * (pw + 16)
        d.rectangle([x, y + 10, x + pw, y + 10 + ph], outline=(70, 72, 80))
        if pair.get("image") and pair.get("ref") and Path(pair["image"]).is_file() and Path(pair["ref"]).is_file():
            a = np.asarray(Image.open(pair["image"]).convert("RGB").resize(
                Image.open(pair["ref"]).size, Image.LANCZOS), dtype=np.int16)
            b = np.asarray(Image.open(pair["ref"]).convert("RGB"), dtype=np.int16)
            dm = np.abs(a - b).max(axis=2)
            dm = np.clip(dm * 6, 0, 255).astype(np.uint8)
            _paste_center(board, _fit(Image.fromarray(np.dstack([dm, dm, dm]), "RGB"), pw - 8, ph - 28),
                          x + 4, y + 14, pw - 8, ph - 28)
        _label(board, (x + 6, y + ph - 22), "|diff| x6", (200, 205, 215), 13)
        y += row_h
    if artifacts:
        _label(board, (margin, y + 8), "artifacts", (255, 226, 150), 18, True)
        y += grid_title_h
        cw, ch = 360, 190
        for i, path in enumerate(artifacts):
            col, row = i % 4, i // 4
            x = margin + col * (cw + 14)
            yy = y + row * 210
            d.rectangle([x, yy, x + cw, yy + ch], outline=(70, 72, 80))
            try:
                im = Image.open(path).convert("RGB")
                _paste_center(board, _fit(im, cw - 8, ch - 26), x + 4, yy + 4, cw - 8, ch - 26)
            except Exception:
                _label(board, (x + 8, yy + 8), "unreadable: %s" % Path(path).name, (255, 150, 150), 12)
            _label(board, (x + 6, yy + ch - 20), Path(path).name[:48], (190, 200, 210), 12)
    # contacts footer
    foot = "contacts: " + "; ".join("%s=%s" % (k, v) for k, v in contacts.items())
    _label(board, (margin, board.height - 40), foot[:200], (150, 160, 175), 13)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    board.save(out_path)
    return out_path


# ------------------------------------------------------------------ ranking

def rank_pairs(pairs):
    ranking = []
    for p in pairs:
        ncc_e = float(p.get("ncc_edge") or 0.0)
        ee = p.get("edge_energy_ratio")
        ee_score = math.exp(-abs(math.log(max(1e-6, float(ee))))) if ee else 0.5
        r64 = p.get("readable64_ncc")
        r64_score = float(r64) if r64 is not None else 0.5
        alpha = p.get("alpha_iou")
        alpha_score = float(alpha) if alpha is not None else 0.5
        score = 0.45 * max(0.0, min(1.0, ncc_e)) + 0.20 * ee_score + 0.20 * max(0.0, min(1.0, r64_score)) \
            + 0.15 * max(0.0, min(1.0, alpha_score))
        ranking.append({"name": p.get("name"), "image": p.get("image"), "score": round(score, 4),
                        "ncc_edge": p.get("ncc_edge"), "mad": p.get("mad"),
                        "edge_energy_ratio": p.get("edge_energy_ratio"),
                        "readable64_ncc": p.get("readable64_ncc"), "alpha_iou": p.get("alpha_iou")})
    ranking.sort(key=lambda r: r["score"], reverse=True)
    return ranking


# ------------------------------------------------------------------ main

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="GuildRepaint mechanical QA")
    ap.add_argument("--stage", required=True)
    ap.add_argument("--out", required=True, help="output directory")
    ap.add_argument("--images", nargs="*", default=[], help="image files/dirs/globs")
    ap.add_argument("--ref", default=None, help="reference dir/file (optional)")
    ap.add_argument("--pairs-file", default=None)
    ap.add_argument("--image-strip", default=None, help="regex removed from image stem before ref lookup")
    ap.add_argument("--ref-suffix", default="", help="try <stem><suffix>.<ext> first (e.g. _rgba)")
    ap.add_argument("--stage-report", nargs="*", default=[], help="stage report JSON files/globs")
    ap.add_argument("--sheet-images", nargs="*", default=[], help="extra artifact images for the contact sheet")
    ap.add_argument("--thresholds", default=str(DEFAULT_THRESHOLDS))
    ap.add_argument("--thresholds-override", default=None,
                    help="path to JSON override or inline JSON object")
    ap.add_argument("--fail-mode", choices=("gate", "screen"), default="gate")
    ap.add_argument("--title", default="")
    ap.add_argument("--ranking", action="store_true", help="write ranking.json (advisory score)")
    args = ap.parse_args(argv)

    t_start = time.time()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    errors = []
    try:
        thresholds_doc = read_json(args.thresholds)
    except Exception as exc:
        print("FATAL: cannot read thresholds %s: %r" % (args.thresholds, exc))
        return 1
    override = None
    if args.thresholds_override:
        try:
            raw = args.thresholds_override.strip()
            override = json.loads(raw) if raw.startswith("{") else read_json(raw)
        except Exception as exc:
            print("FATAL: cannot read thresholds override: %r" % (exc,))
            return 1
    composed = compose_thresholds(thresholds_doc, args.stage, override)

    try:
        pairs = build_pairs(args)
    except SystemExit as exc:
        # pairing errors are QA failures, not crashes: record and fail
        pairs = []
        errors.append({"kind": "pairing", "detail": str(exc)})
    reports = []
    for spec in args.stage_report or []:
        for m in sorted(glob.glob(spec, recursive=True)) or ([spec] if Path(spec).is_file() else []):
            try:
                data = read_json(m)
                reports.append({"file": str(m), "sha256": sha256_file(Path(m)).get("sha256"), "data": data})
            except Exception as exc:
                errors.append({"kind": "stage_report_unreadable", "file": str(m), "detail": repr(exc)})

    image_only = []
    if not args.ref and not args.pairs_file:
        for p in collect_files(args.images):
            rec = {"name": p.stem, "image": str(p)}
            rec.update(image_metrics(str(p)))
            image_only.append(rec)
        pairs = []

    pair_records = []
    for item in pairs:
        try:
            if item.get("ref") is not None:
                rec = compute_pair(str(item["image"]), str(item["ref"]), name=item["name"])
                rec["strip_removed"] = item.get("strip_removed", False)
            else:
                rec = {"name": item["name"], "image": str(item["image"])}
                rec.update(image_metrics(str(item["image"])))
            pair_records.append(rec)
        except Exception as exc:
            errors.append({"kind": "metric_error", "pair": item.get("name"), "image": str(item.get("image")),
                           "detail": repr(exc)})

    fails, warns, aggregates, report_records = evaluate(pair_records, image_only, reports, composed)
    for err in errors:
        fails.append({"kind": err.get("kind"), "detail": err.get("detail", ""), "value": None, "threshold": None})

    verdict = "PASS" if not fails else ("SCREEN" if args.fail_mode == "screen" else "FAIL")
    if verdict == "PASS" and warns:
        verdict = "WARN"
    metrics = {
        "schema": "guildrepaint.pipeline.qa.metrics/1",
        "qa_version": QA_VERSION,
        "stage": args.stage,
        "title": args.title,
        "generated_at": now_iso(),
        "verdict": verdict,
        "fail_mode": args.fail_mode,
        "thresholds": {
            "file": str(Path(args.thresholds)),
            "sha256": sha256_file(Path(args.thresholds)).get("sha256"),
            "override": override,
            "used": composed["sections"],
        },
        "pairs": pair_records,
        "image_only": image_only,
        "aggregates": aggregates,
        "stage_reports": report_records,
        "inputs": [sha256_file(Path(p)) for p in collect_files(args.images) if Path(p).is_file()],
        "failures": fails,
        "warnings": warns,
        "counts": {"pairs": len(pair_records), "image_only": len(image_only),
                   "failures": len(fails), "warnings": len(warns)},
        "seconds": round(time.time() - t_start, 3),
    }
    write_json(out_dir / "metrics.json", metrics)
    exceptions = {
        "schema": "guildrepaint.pipeline.qa.exceptions/1",
        "qa_version": QA_VERSION,
        "stage": args.stage,
        "generated_at": metrics["generated_at"],
        "verdict": verdict,
        "failures": fails,
        "warnings": warns,
        "contacts": {"metrics": str(out_dir / "metrics.json"), "thresholds": str(args.thresholds)},
    }
    write_json(out_dir / "exceptions.json", exceptions)
    if args.ranking or args.fail_mode == "screen":
        ranking = rank_pairs(pair_records)
        write_json(out_dir / "ranking.json", {
            "schema": "guildrepaint.pipeline.qa.ranking/1", "stage": args.stage,
            "generated_at": metrics["generated_at"],
            "note": "advisory mechanical score only; NOT an art acceptance judgement; "
                    "a human/LLM milestone must still pick the winner from the contact sheet",
            "ranking": ranking})
    artifacts = []
    for spec in args.sheet_images or []:
        for m in sorted(glob.glob(spec, recursive=True)):
            if Path(m).is_file():
                artifacts.append(Path(m))
    sheet = None
    sheet_paths = []
    try:
        chunk = 14
        groups = [pair_records[i:i + chunk] for i in range(0, len(pair_records), chunk)] or [[]]
        for gi, group in enumerate(groups, 1):
            fn = out_dir / ("contact_sheet.png" if gi == 1 else ("contact_sheet_%02d.png" % gi))
            suffix = "" if len(groups) == 1 else "  (%d/%d)" % (gi, len(groups))
            build_contact_sheet(group, fails, warns, args.stage, verdict, fn,
                                contacts={"thresholds": composed["sections"].get("stage_report") and "stage_report+metrics" or "metrics",
                                          "qa_version": QA_VERSION},
                                artifacts=(artifacts if gi == 1 else []),
                                title=(args.title or ("%s mechanical QA" % args.stage)) + suffix)
            sheet_paths.append(str(fn))
        sheet = out_dir / "contact_sheet.png"
        sheet_rel = str(sheet)
        metrics["contact_sheets"] = sheet_paths
    except Exception as exc:
        sheet_rel = None
        fails.append({"kind": "contact_sheet_error", "detail": repr(exc)})
    metrics["failures"] = fails
    metrics["counts"]["failures"] = len(fails)
    write_json(out_dir / "metrics.json", metrics)
    exceptions["failures"] = fails
    write_json(out_dir / "exceptions.json", exceptions)

    summary = {"stage": args.stage, "verdict": verdict, "failures": len(fails), "warnings": len(warns),
               "pairs": len(pair_records), "metrics": str(out_dir / "metrics.json"),
               "exceptions": str(out_dir / "exceptions.json"), "contact_sheet": sheet_rel}
    print(json.dumps(summary, ensure_ascii=False))
    if fails and args.fail_mode == "gate":
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        sys.exit(1)