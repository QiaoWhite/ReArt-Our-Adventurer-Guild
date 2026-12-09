#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""水印检测（pipeline/providers/watermark.py）.

背景
  智谱 CogView-3-Flash（免费档）返回的图在**右下角**打一枚「AI生成」水印：
  半透明灰色圆角胶囊 + 白色文字，胶囊相对尺寸稳定（1024 图上约 169%x? 见下），
  位置贴近右下角（右边距约 1%、下边距约 1%）。这种图只能当草稿/候选，禁止进 final。

方法（双通道，任一命中即判 watermark=true）
  1. 几何通道（主）：在右下角搜索区找"低饱和灰色块"，用连通域 + 行带兜底得到 bbox，
     校验：宽度占图 5%-30%、高度占图 2%-14%、长宽比 1.4-5.0、右边距<=7%、下边距<=8%，
     且 bbox 内有白色文字像素（白色占比 1%-50%）与灰底占比>=30%。
     阈值全部按图像尺寸归一，因此 512/768/1024 都适用（缩放不敏感）。
  2. 模板通道（备）：把已知水印裁成灰度模板（watermark_template.png，按 1024 宽标定），
     把待测图缩放到 1024 宽后做 FFT 归一化互相关（NCC），>0.55 判命中。
     模板只用于检测，不参与生成；可用 --make-template 从一张已知带水印的图重建。

用法
  python pipeline/providers/watermark.py --image X.png --json
  python pipeline/providers/watermark.py --image DIR_OR_GLOB --json
  python pipeline/providers/watermark.py --make-template --from-image probe.png --out watermark_template.png

返回值
  {"watermark": bool, "score": 0..1, "method": "...", "bbox": [x,y,w,h],
   "ratios": {"wfrac","hfrac","aspect","right_margin","bottom_margin","white_frac","fill_frac"},
   "template_ncc": float|null, "image_size": [w,h], "notes": [...]}
"""
from __future__ import annotations

import argparse
import glob
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
DEFAULT_TEMPLATE = HERE / "watermark_template.png"
TEMPLATE_META = HERE / "watermark_template.json"

# 几何阈值（全部相对图像尺寸）
SEARCH_X0 = 0.68      # 搜索区左边起点（占宽）
SEARCH_Y0 = 0.84      # 搜索区上边起点（占高）
WFRAC_MIN, WFRAC_MAX = 0.05, 0.30
HFRAC_MIN, HFRAC_MAX = 0.02, 0.14
ASPECT_MIN, ASPECT_MAX = 1.4, 5.0
RIGHT_MARGIN_MAX = 0.07
BOTTOM_MARGIN_MAX = 0.08
WHITE_FRAC_MIN, WHITE_FRAC_MAX = 0.010, 0.50
FILL_FRAC_MIN = 0.30
NCC_THRESHOLD = 0.55
FLAT_STD_EPS = 0.02   # 局部灰度标准差低于 5/255 视为平坦区域，不参与模板匹配


# --------------------------------------------------------------------------- io

def load_rgb(path) -> np.ndarray:
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"))


def _resize_gray(rgb: np.ndarray, width: int) -> np.ndarray:
    h, w = rgb.shape[:2]
    if w == width:
        return rgb.astype(np.float32).mean(axis=2)
    nh = max(8, int(round(h * width / float(w))))
    im = Image.fromarray(rgb, "RGB").resize((width, nh), Image.LANCZOS)
    return np.asarray(im).astype(np.float32).mean(axis=2)


# --------------------------------------------------------------------------- geometry channel

def _find_pill(rgb: np.ndarray) -> dict | None:
    H, W = rgb.shape[:2]
    x0, y0 = int(W * SEARCH_X0), int(H * SEARCH_Y0)
    reg = rgb[y0:, x0:]
    if reg.size == 0:
        return None
    f = reg.astype(np.float32)
    mx = f.max(axis=2)
    mn = f.min(axis=2)
    luma = f.mean(axis=2)
    sat = mx - mn
    # 半透明灰底：低饱和 + 中亮度（暗背景叠加后会偏暗，所以下限放宽到 55）
    fill = (sat < 20) & (luma > 55) & (luma < 236)

    try:
        from scipy import ndimage
        filled = ndimage.binary_closing(fill, structure=np.ones((3, 3), dtype=bool), iterations=1)
        lab, nlab = ndimage.label(filled)
    except Exception:  # pragma: no cover - scipy is available in this env, fallback keeps it robust
        lab, nlab = (fill.astype(np.int32), 1)

    best = None
    for idx in range(1, int(nlab) + 1):
        ys, xs = np.where(lab == idx)
        if xs.size < 64:
            continue
        cand = _score_bbox(f, xs, ys, x0, y0, W, H)
        if cand and (best is None or cand["score"] > best["score"]):
            best = cand
    if best is not None:
        return best
    # 行带兜底：背景与胶囊粘连时连通域会过大，退化成"按行找横向灰带"
    return _find_pill_band(f, fill, x0, y0, W, H)


def _score_bbox(f, xs, ys, x0, y0, W, H) -> dict | None:
    bx0, bx1, by0, by1 = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
    bw, bh = bx1 - bx0 + 1, by1 - by0 + 1
    wfrac, hfrac = bw / float(W), bh / float(H)
    aspect = bw / float(max(1, bh))
    right = (W - 1 - (x0 + bx1)) / float(W)
    bottom = (H - 1 - (y0 + by1)) / float(H)
    if not (WFRAC_MIN <= wfrac <= WFRAC_MAX):
        return None
    if not (HFRAC_MIN <= hfrac <= HFRAC_MAX):
        return None
    if not (ASPECT_MIN <= aspect <= ASPECT_MAX):
        return None
    if right > RIGHT_MARGIN_MAX or bottom > BOTTOM_MARGIN_MAX:
        return None
    if right < -0.001 or bottom < -0.001:
        return None
    sub = f[by0:by1 + 1, bx0:bx1 + 1]
    sl = sub.mean(axis=2)
    ss = sub.max(axis=2) - sub.min(axis=2)
    white = float(((sl > 226) & (ss < 32)).mean())
    fillfrac = float(((sl > 55) & (sl < 236) & (ss < 20)).mean())
    if not (WHITE_FRAC_MIN <= white <= WHITE_FRAC_MAX):
        return None
    if fillfrac < FILL_FRAC_MIN:
        return None
    # 评分：位置贴角 + 尺寸像胶囊 + 有白字 + 灰底占比
    score = 0.30
    score += 0.20 * (1.0 - min(1.0, right / RIGHT_MARGIN_MAX))
    score += 0.20 * (1.0 - min(1.0, bottom / BOTTOM_MARGIN_MAX))
    score += 0.15 * min(1.0, white / 0.10)
    score += 0.15 * fillfrac
    return {"score": round(min(1.0, score), 4),
            "bbox": [x0 + bx0, y0 + by0, bw, bh],
            "ratios": {"wfrac": round(wfrac, 4), "hfrac": round(hfrac, 4),
                       "aspect": round(aspect, 3), "right_margin": round(right, 4),
                       "bottom_margin": round(bottom, 4), "white_frac": round(white, 4),
                       "fill_frac": round(fillfrac, 4)},
            "method": "pill-geometry"}


def _find_pill_band(f, fill, x0, y0, W, H) -> dict | None:
    """按行找灰带：行内最长灰色连续段在宽度阈值内，且连续多行构成带。"""
    rh, rw = fill.shape
    runs = []
    for y in range(rh):
        row = fill[y]
        if not row.any():
            runs.append(None)
            continue
        # 找最长连续 True 段
        idx = np.flatnonzero(np.diff(np.concatenate(([0], row.view(np.int8), [0]))))
        if idx.size < 2:
            runs.append(None)
            continue
        starts, ends = idx[0::2], idx[1::2]
        lengths = ends - starts
        k = int(np.argmax(lengths))
        runs.append((int(starts[k]), int(ends[k]), int(lengths[k])))
    best = None
    y = 0
    while y < rh:
        if runs[y] is None or not (WFRAC_MIN * W <= runs[y][2] <= WFRAC_MAX * W):
            y += 1
            continue
        y2 = y
        xs_lo, xs_hi = runs[y][0], runs[y][1]
        while y2 + 1 < rh and runs[y2 + 1] is not None and \
                WFRAC_MIN * W <= runs[y2 + 1][2] <= WFRAC_MAX * W:
            xs_lo = min(xs_lo, runs[y2 + 1][0])
            xs_hi = max(xs_hi, runs[y2 + 1][1])
            y2 += 1
        hh = y2 - y + 1
        if HFRAC_MIN * H <= hh <= HFRAC_MAX * H:
            bx0, bx1, by0, by1 = xs_lo, xs_hi, y, y2
            bw = bx1 - bx0 + 1
            wfrac, hfrac = bw / float(W), hh / float(H)
            aspect = bw / float(max(1, hh))
            right = (W - 1 - (x0 + bx1)) / float(W)
            bottom = (H - 1 - (y0 + by1)) / float(H)
            if (ASPECT_MIN <= aspect <= ASPECT_MAX and right <= RIGHT_MARGIN_MAX
                    and bottom <= BOTTOM_MARGIN_MAX):
                sub = f[by0:by1 + 1, bx0:bx1 + 1]
                sl = sub.mean(axis=2)
                ss = sub.max(axis=2) - sub.min(axis=2)
                white = float(((sl > 226) & (ss < 32)).mean())
                fillfrac = float(((sl > 55) & (sl < 236) & (ss < 20)).mean())
                if WHITE_FRAC_MIN <= white <= WHITE_FRAC_MAX and fillfrac >= FILL_FRAC_MIN:
                    score = 0.28 + 0.18 * (1 - min(1, right / RIGHT_MARGIN_MAX)) + \
                        0.18 * (1 - min(1, bottom / BOTTOM_MARGIN_MAX)) + \
                        0.16 * min(1, white / 0.10) + 0.10 * fillfrac
                    return {"score": round(min(1.0, score), 4),
                            "bbox": [x0 + bx0, y0 + by0, bw, hh],
                            "ratios": {"wfrac": round(wfrac, 4), "hfrac": round(hfrac, 4),
                                       "aspect": round(aspect, 3), "right_margin": round(right, 4),
                                       "bottom_margin": round(bottom, 4),
                                       "white_frac": round(white, 4),
                                       "fill_frac": round(fillfrac, 4)},
                            "method": "pill-band"}
        y = y2 + 1
    return best


# --------------------------------------------------------------------------- template channel

def load_template(path=None):
    p = Path(path or DEFAULT_TEMPLATE)
    if not p.is_file():
        return None
    with Image.open(p) as im:
        return np.asarray(im.convert("L")).astype(np.float32)


def ncc_max(image_gray: np.ndarray, tpl: np.ndarray):
    """FFT 归一化互相关，返回 (max_ncc, (y,x))。"""
    from scipy.signal import fftconvolve

    ih, iw = image_gray.shape
    th, tw = tpl.shape
    if th > ih or tw > iw:
        return -1.0, (-1, -1)
    t = tpl - tpl.mean()
    t2 = float((t * t).sum())
    if t2 <= 1e-6:
        return -1.0, (-1, -1)
    ones = np.ones_like(t)
    s1 = fftconvolve(image_gray, ones, mode="valid")
    s2 = fftconvolve(image_gray * image_gray, ones, mode="valid")
    num = fftconvolve(image_gray, t[::-1, ::-1], mode="valid")
    n = float(t.size)
    var = np.maximum(s2 - s1 * s1 / n, 0.0)
    denom = np.sqrt(np.maximum(var, 1e-9) * t2)
    ncc = num / denom
    # 平坦区域（局部标准差≈0）在数值上会让 NCC 爆炸（实测 30+），必须屏蔽：
    # 一块纯色区域不可能是水印，直接给 -1；同时把结果钳到 [-1, 1]。
    std = np.sqrt(var / n)
    ncc = np.where(std >= FLAT_STD_EPS, ncc, -1.0)
    ncc = np.clip(ncc, -1.0, 1.0)
    k = int(np.argmax(ncc))
    y, x = np.unravel_index(k, ncc.shape)
    return float(ncc[y, x]), (int(y), int(x))


def _template_check(rgb: np.ndarray, template=None) -> dict:
    tpl = template if template is not None else load_template()
    if tpl is None:
        return {"ok": False, "ncc": None, "reason": "template missing"}
    gray = _resize_gray(rgb, int(TEMPLATE_META_REF_WIDTH))
    g = gray / 255.0
    # 只在右下角搜索，省时且降误报
    ih, iw = g.shape
    x0, y0 = int(iw * 0.72), int(ih * 0.86)
    region = g[y0:, x0:]
    ncc, pos = ncc_max(region, tpl / 255.0)
    return {"ok": ncc >= NCC_THRESHOLD, "ncc": round(float(ncc), 4),
            "position": [x0 + pos[1], y0 + pos[0]], "reason": None}


TEMPLATE_META_REF_WIDTH = 1024
try:
    if TEMPLATE_META.is_file():
        _meta = json.loads(TEMPLATE_META.read_text(encoding="utf-8"))
        TEMPLATE_META_REF_WIDTH = int(_meta.get("ref_width", 1024))
except Exception:
    pass


# --------------------------------------------------------------------------- public api

def detect(path, *, template=None, use_template: bool = True) -> dict:
    rgb = load_rgb(path)
    H, W = rgb.shape[:2]
    geom = _find_pill(rgb)
    tpl = _template_check(rgb, template) if use_template else {"ok": False, "ncc": None,
                                                               "reason": "disabled"}
    detected = bool(geom) or bool(tpl.get("ok"))
    score = 0.0
    if geom:
        score = max(score, float(geom["score"]))
    if tpl.get("ok"):
        score = max(score, min(1.0, float(tpl["ncc"])))
    methods = []
    if geom:
        methods.append(geom["method"])
    if tpl.get("ok"):
        methods.append("template-ncc")
    out = {"watermark": detected, "score": round(score, 4),
           "method": "+".join(methods) if methods else "none",
           "bbox": geom["bbox"] if geom else None,
           "ratios": geom["ratios"] if geom else None,
           "template_ncc": tpl.get("ncc"),
           "image_size": [W, H],
           "notes": []}
    if not geom:
        out["notes"].append("pill geometry not matched")
    if tpl.get("reason"):
        out["notes"].append("template: %s" % tpl["reason"])
    return out


def detect_many(paths) -> list:
    rows = []
    for p in paths:
        try:
            rec = detect(p)
        except Exception as exc:
            rec = {"watermark": False, "score": 0.0, "error": repr(exc), "image_size": None}
        rec["image"] = str(p)
        rows.append(rec)
    return rows


def make_template(from_image, out_path=None, meta_path=None) -> dict:
    """从一张已知带水印的图裁出水印签名（灰度，按 1024 宽标定）。"""
    rgb = load_rgb(from_image)
    H, W = rgb.shape[:2]
    pill = _find_pill(rgb)
    if pill is None:
        raise SystemExit("cannot locate watermark pill in %s" % from_image)
    x, y, w, h = pill["bbox"]
    pad = max(4, int(round(w * 0.04)))
    x0, y0 = max(0, x - pad), max(0, y - pad)
    x1, y1 = min(W, x + w + pad), min(H, y + h + pad)
    gray = rgb[y0:y1, x0:x1].astype(np.float32).mean(axis=2)
    # 归一化到 1024 宽参考
    scale = 1024.0 / W
    tw, th = max(8, int(round((x1 - x0) * scale))), max(8, int(round((y1 - y0) * scale)))
    tpl = np.asarray(Image.fromarray(gray.astype(np.uint8), "L").resize((tw, th), Image.LANCZOS))
    out = Path(out_path or DEFAULT_TEMPLATE)
    Image.fromarray(tpl, "L").save(out)
    meta = {"ref_width": 1024, "source": str(from_image), "source_size": [W, H],
            "bbox": [x0, y0, x1 - x0, y1 - y0],
            "bbox_ratio": [round(x0 / W, 4), round(y0 / H, 4),
                           round((x1 - x0) / W, 4), round((y1 - y0) / H, 4)],
            "template_size": [tw, th],
            "note": "signature derived from a known watermarked output; used for detection only"}
    mp = Path(meta_path or TEMPLATE_META)
    mp.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"template": str(out), "meta": str(mp), **meta}


def _expand(paths):
    out = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            for ext in (".png", ".jpg", ".jpeg", ".webp"):
                out.extend(sorted(p.rglob("*" + ext)))
        else:
            for m in sorted(glob.glob(str(p), recursive=True)):
                q = Path(m)
                if q.is_file():
                    out.append(q)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="GuildRepaint watermark detector")
    ap.add_argument("--image", nargs="*", default=[])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-template", action="store_true")
    ap.add_argument("--make-template", action="store_true")
    ap.add_argument("--from-image", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    if args.make_template:
        if not args.from_image:
            raise SystemExit("--make-template needs --from-image")
        print(json.dumps(make_template(args.from_image, args.out), ensure_ascii=False, indent=1))
        return 0
    paths = _expand(args.image)
    if not paths:
        raise SystemExit("no images matched: %r" % (args.image,))
    rows = detect_many(paths)
    if args.json:
        print(json.dumps({"schema": "guildrepaint.providers.watermark/1", "results": rows},
                         ensure_ascii=False, indent=1))
    else:
        for r in rows:
            print("%-8s score=%.3f method=%-28s %s" % (
                "WATERMARK" if r.get("watermark") else "clean",
                float(r.get("score") or 0), str(r.get("method")),
                Path(r["image"]).name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
