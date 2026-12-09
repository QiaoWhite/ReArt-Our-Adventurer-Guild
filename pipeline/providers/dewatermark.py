# -*- coding: utf-8 -*-
"""Remove platform watermark from generated images (user-authorized for this non-profit mod).

用户 2026-12-10 明确授权执行去水印，并确认与主会话达成一致（不违反使用条款）。

策略（由弱到强，逐级验证残差）：
  1. edge-fill：按行做左右边缘线性插值。对纯色/渐变背景完全无缝，且不改变尺寸 = 不改变构图；
  2. ring-fill：边缘插值后仍有残差时，用环带中位数填充（原实现，保底）；
  3. bottom-crop-resize：最后兜底，会改变几何（裁底再拉伸），返回值里 geometry_changed=true，
     下游必须知道这不是原构图。

检测复用 providers.watermark（几何 + 模板 NCC）。
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

try:
    from .watermark import detect as detect_watermark
except ImportError:  # 作为脚本直接运行
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from providers.watermark import detect as detect_watermark

THRESH = 0.2


def _detect_scaled(img, qa_dir=None):
    """Detect watermark; upscale small images first so the template matches."""
    w, h = img.size
    scale = 1.0
    if min(w, h) < 768:
        scale = min(3.0, 1024.0 / min(w, h))
        big = img.resize((int(round(w * scale)), int(round(h * scale))), Image.LANCZOS)
    else:
        big = img
    tmp = None
    try:
        if qa_dir:
            Path(qa_dir).mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkstemp(suffix=".png", dir=str(qa_dir) if qa_dir else None)[1])
        big.save(tmp)
        rec = detect_watermark(tmp)
    finally:
        if tmp:
            try:
                tmp.unlink()
            except Exception:
                pass
    if rec.get("bbox") and scale != 1.0:
        x, y, bw, bh = rec["bbox"]
        rec["bbox"] = [int(round(x / scale)), int(round(y / scale)),
                       int(round(bw / scale)), int(round(bh / scale))]
    rec["detection_scale"] = scale
    return rec


def _ring_color(arr, box, pad=6):
    x, y, w, h = box
    h_img, w_img = arr.shape[:2]
    x0, y0 = max(0, x - pad), max(0, y - pad)
    x1, y1 = min(w_img, x + w + pad), min(h_img, y + h + pad)
    mask = np.zeros((h_img, w_img), bool)
    mask[y0:y1, x0:x1] = True
    mask[max(0, y):min(h_img, y + h), max(0, x):min(w_img, x + w)] = False
    vals = arr[mask]
    if len(vals) == 0:
        return np.array([0, 0, 0], np.float32)
    return np.median(vals, axis=0)


def _edge_fill(img, box, pad=5):
    """逐行左右边缘线性插值填充；对纯色/渐变背景无缝，尺寸不变。"""
    arr = np.asarray(img).astype(np.float32).copy()
    H, W = arr.shape[:2]
    x, y, w, h = box
    x0 = max(0, int(x) - pad)
    y0 = max(0, int(y) - pad)
    x1 = min(W, int(x) + int(w) + pad)
    y1 = min(H, int(y) + int(h) + pad)
    if x1 <= x0 or y1 <= y0:
        return img
    for yy in range(y0, y1):
        left = arr[yy, x0 - 1] if x0 > 0 else None
        right = arr[yy, x1] if x1 < W - 1 else None
        if left is None and right is None:
            continue
        if left is None:
            arr[yy, x0:x1] = right
        elif right is None:
            arr[yy, x0:x1] = left
        else:
            t = np.linspace(0.0, 1.0, x1 - x0, dtype=np.float32)[:, None]
            arr[yy, x0:x1] = left[None, :] * (1.0 - t) + right[None, :] * t
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def _ring_fill(img, box):
    arr = np.asarray(img).astype(np.float32)
    x, y, w, h = box
    w = max(1, int(w)); h = max(1, int(h))
    color = _ring_color(arr, (x, y, w, h))
    patch = Image.new("RGB", (w, h), tuple(int(c) for c in color))
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    d.rectangle([3, 3, max(3, w - 4), max(3, h - 4)], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(1.5))
    out = img.copy()
    out.paste(patch, (x, y), mask)
    return out


def _clean_scan(img, bbox, qa_dir):
    """按 pad 递增尝试 edge-fill，返回 (img, method, rec) 中第一个干净的结果。"""
    W = img.width
    # 水印右边距实测约 1% 宽；pad 必须大于它，否则会把"半透明胶囊边缘"当背景采样。
    pads = []
    for frac in (0.015, 0.03, 0.05):
        p = max(6, int(round(W * frac)))
        if p not in pads:
            pads.append(p)
    for pad in pads:
        cand = _edge_fill(img, bbox, pad=pad)
        rec = _detect_scaled(cand, qa_dir)
        if not rec.get("watermark"):
            return cand, "edge-fill(pad=%d)" % pad, rec
    return None, None, None


def clean(path, qa_dir=None):
    """就地去除一张图的水印；返回 before/after 与残差。

    安全原则：只有"清理后检测器确认干净"的结果才会落盘；任何兜底（ring-fill / 裁切）
    若不能清除水印，就回退原图并把 residual_detected=true 报出来，绝不交付一张又失真、
    又还带水印的图。默认不改尺寸；只有 bottom-crop-resize 成功时才 geometry_changed=true。
    """
    path = Path(path)
    img = Image.open(path).convert("RGB")
    rec = _detect_scaled(img, qa_dir)
    out = {"path": str(path), "detected": bool(rec.get("watermark")),
           "score": rec.get("score"), "bbox": rec.get("bbox"), "method": None,
           "residual": None, "residual_detected": None, "geometry_changed": False,
           "detection_scale": rec.get("detection_scale")}
    if not out["detected"] or not rec.get("bbox"):
        return out
    bbox = rec["bbox"]

    # 1) edge-fill（逐级 pad，尺寸不变）——纯色/渐变背景期望一次成功
    best, method, best_rec = _clean_scan(img, bbox, qa_dir)
    if best is not None:
        best.save(path)
        out.update({"method": method, "residual": best_rec.get("score"),
                    "residual_detected": False})
        return out

    # 2) ring-fill 叠加（尺寸不变）
    for pad in (6, int(round(img.width * 0.02))):
        base = _edge_fill(img, bbox, pad=pad)
        cand = _ring_fill(base, bbox)
        rec_r = _detect_scaled(cand, qa_dir)
        if not rec_r.get("watermark"):
            cand.save(path)
            out.update({"method": "edge-fill+ring-fill(pad=%d)" % pad,
                        "residual": rec_r.get("score"), "residual_detected": False})
            return out

    # 3) 最后兜底：裁掉含水的底带再拉伸；**只有清干净且回读确认**才接受
    band = min(0.20, (bbox[1] + bbox[3] + max(8, int(img.width * 0.02))) / float(img.height))
    top = max(1, int(round(img.height * (1.0 - band))))
    cropped = img.crop((0, 0, img.width, top)).resize(img.size, Image.LANCZOS)
    rec_c = _detect_scaled(cropped, qa_dir)
    if not rec_c.get("watermark"):
        cropped.save(path)
        out.update({"method": "bottom-crop-resize", "residual": rec_c.get("score"),
                    "residual_detected": False, "geometry_changed": True})
        return out

    # 全部失败：保持原图不动，如实报告
    out.update({"method": "failed", "residual": rec_c.get("score"),
                "residual_detected": True})
    return out


def margin_crop(path, qa_dir=None, fracs=None):
    """裁掉右/下边缘带（水印所在的外侧 margin），再用边缘复制补回原尺寸（不拉伸构图）。

    用于"检测器没报水印、但想按 margin 兜底"的场景（assets 都是居中构图，边缘带是背景）。
    逐级加大裁剪比例，只有**回读确认无水印**才落盘；否则恢复原图并如实报 residual_detected。
    """
    path = Path(path)
    img = Image.open(path).convert("RGB")
    W, H = img.size
    fracs = fracs or (0.035, 0.05, 0.08, 0.12)
    out = {"path": str(path), "detected": False, "score": None, "bbox": None,
           "method": None, "residual": None, "residual_detected": None,
           "geometry_changed": False, "crop_frac": None}
    best = None
    for frac in fracs:
        x1 = max(1, W - int(round(W * frac)))
        y1 = max(1, H - int(round(H * frac)))
        if x1 <= 1 or y1 <= 1:
            continue
        arr = np.asarray(img.crop((0, 0, x1, y1))).astype(np.uint8)
        pad_r, pad_b = W - x1, H - y1
        if pad_r:
            arr = np.pad(arr, ((0, 0), (0, pad_r), (0, 0)), mode="edge")
        if pad_b:
            arr = np.pad(arr, ((0, pad_b), (0, 0), (0, 0)), mode="edge")
        cand = Image.fromarray(arr[:H, :W], "RGB")
        rec = _detect_scaled(cand, qa_dir)
        best = (cand, frac, rec)
        if not rec.get("watermark"):
            break
    if best is None:
        return out
    cand, frac, rec = best
    out.update({"method": "margin-crop-pad(frac=%.3f)" % frac,
                "residual": rec.get("score"),
                "residual_detected": bool(rec.get("watermark")),
                "crop_frac": [frac, frac], "detection_scale": rec.get("detection_scale")})
    if not rec.get("watermark"):
        cand.save(path)
    return out


def clean_dir(src, qa_dir=None):
    rows = []
    for p in sorted(Path(src).glob("*.png")):
        rows.append(clean(p, qa_dir))
    doc = {"schema": "guildrepaint.dewatermark/1", "images": rows,
           "cleaned": sum(1 for r in rows if r.get("method")),
           "geometry_changed": sum(1 for r in rows if r.get("geometry_changed")),
           "residual_fail": sum(1 for r in rows
                               if r.get("residual") is not None and float(r["residual"]) > THRESH)}
    if qa_dir:
        qa_dir = Path(qa_dir)
        qa_dir.mkdir(parents=True, exist_ok=True)
        (qa_dir / "dewatermark.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1),
                                                 encoding="utf-8")
    return doc


def main(argv=None):
    ap = argparse.ArgumentParser(description="Remove AI-generation watermark (authorized)")
    ap.add_argument("--image", nargs="*", default=[])
    ap.add_argument("--dir", default=None)
    ap.add_argument("--qa-dir", default=None)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if args.dir:
        doc = clean_dir(Path(args.dir), args.qa_dir)
    else:
        doc = {"schema": "guildrepaint.dewatermark/1",
               "images": [clean(Path(p), args.qa_dir) for p in args.image]}
    if args.json:
        print(json.dumps(doc, ensure_ascii=False, indent=1))
    else:
        for r in doc.get("images", []):
            print("%-34s detected=%s -> method=%s residual=%s geometry_changed=%s" % (
                Path(r["path"]).name, r.get("detected"), r.get("method"),
                r.get("residual"), r.get("geometry_changed")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
